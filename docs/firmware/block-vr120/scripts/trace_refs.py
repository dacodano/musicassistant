#!/usr/bin/env python3
"""Heuristic META constant-reference finder for this specific VR-120 build.
Run from repository root after mapping and producing work/disasm/*.txt.
Linear register tracking, not decompilation or proof of runtime reachability.
"""
import re, pathlib, csv, bisect
# map the bytes; conservative register tracking within straight-line blocks.
files=sorted(pathlib.Path('analysis-output/mapped').glob('*.bin'))
ranges=sorted((int(f.stem,16),f.read_bytes()) for f in files)
starts=[i[0] for i in ranges]
def read(addr,n):
 idx=bisect.bisect_right(starts,addr)-1
 if idx<0:return None
 a,d=ranges[idx]
 if addr+n>a+len(d):return None
 return d[addr-a:addr-a+n]
def ptr(addr):
 d=read(addr,4); return int.from_bytes(d,'little') if d is not None else None
targets={}
for r in csv.DictReader(open('analysis/targets.tsv'),delimiter='\t'):
 targets[int(r['mapped_address'],16)]=r['string']
# build additional targets using offsets from core strings
b=pathlib.Path('analysis-output/core.bin').read_bytes()
rec=list(csv.DictReader(open('analysis-output/mapped/records.csv')))
for name in ['FSB_TYPE_DATA_FLAC','FLACREF','flacErrorCallback','fLaCID3','decoder input error!!','decoder decode error!!','decoder write PCM error!!','i2sSendAudio(): [stream-ID = discardStreamId] => dropping buffer','I2SRecvData(): FSB_TYPE_DATA_PCM stream %u, type %u, channel %u, len %u','PMS_EVT_TRACK_DECODER_ERROR','PMS_EVT_TRACK_UNDERFLOWED','PMS_EVT_METADATA_UPDATED','DMR_EM_MEDIA_INFO','DMR_EM_MEDIA_TRANSITION','dmrCtPmsCallback','dmrMtGenerateCallback','dmrCtCmdDpqListAddItem','%s - Added next URI and metadata','dc:title','upnp:artist','upnp:album','upnp:albumArtURI','SetAVTransportURI','SetNextAVTransportURI','ACTIVE_BUFFERING','Playback buffer','Decode error','Artist: ','Album: ','Wiedergabe-Puffer','PMS_EVT_TRACK_INFO_UPDATED','netremote.play.info.artist','netremote.play.info.name','netremote.play.info.text','netremote.play.info.graphicuri','Spotify server did not send image URL']:
 pos=0
 while True:
  o=b.find(name.encode()+b'\0',pos)
  if o<0:break
  pos=o+1
  for r in rec:
   foff=int(r['core_offset'],16); a=int(r['address_candidate'],16)
   if foff<=o<foff+int(r['payload_size']):
    targets[a+o-foff]=name
    break
# metadata node IDs.
for r in csv.DictReader(open('analysis/fsapi-node-table.tsv'),delimiter='\t'):targets[int(r['observed_id'],16)]=r['name']+' ID'
reg=r'([\w.]+)'
linepat=re.compile(r'^([0-9a-f]+):\s+([0-9a-f]{8})\s+(\S+)\s*(.*?)\s*$')
getpat=re.compile(r'^([\w.]+),\[([\w.]+)(?:\+#(-?\d+|0x[0-9a-f]+))?\]$')
def imm(x):
 try:return int(x.strip('#'),0)
 except:return None
def run():
 hits=[]
 for dfile in sorted(pathlib.Path('work/disasm').glob('*.txt')):
  start=int(dfile.stem,16)
  gp=0xb068a378 if 0xb040b000<=start<=0xb0642164 else 0xb01302e8 if 0xb00f8000<=start<=0xb012ce20 else None
  state={'A1GbP':(gp,[])} if gp else {}
  def reset():
   state.clear()
   if gp:state['A1GbP']=(gp,[])
  def save(dst, v, trail, ip, line):
   if v is None:
    if dst!='A1GbP':state.pop(dst,None)
    return
   v &= 0xffffffff
   trace=(trail+[ip])[-8:]
   state[dst]=(v,trace)
   if v in targets: hits.append((ip,targets[v],v,dst,trace,line))
  for line in dfile.open():
   m=linepat.match(line)
   if not m:continue
   ip,word,op,args=m.groups();ip=int(ip,16);parts=args.split(',')
   if op.startswith('CALL') or op=='JUMP' or op=='SWITCH' or op=='B' or op=='RTI' or (op=='MOV' and args.startswith('PC,')):
    reset();continue
   if re.fullmatch(r'B[A-Z]+',op):
    # fallthrough assumption, conservative: clear registers except GP
    reset();continue
   if op=='MOVT' and len(parts)==2 and imm(parts[1]) is not None:
    save(parts[0],imm(parts[1])<<16,[],ip,line.strip());continue
   if op=='MOV' and len(parts)==2:
    src=parts[1];t=state.get(src)
    if t:save(parts[0],t[0],t[1],ip,line.strip())
    else:save(parts[0],imm(src),[],ip,line.strip())
    continue
   if op in ('ADD','ADDT','SUB','ADDS','SUBS') and len(parts)==3:
    dst,src,constant=parts;t=state.get(src);val=imm(constant)
    if t and val is not None:save(dst,t[0]+((-1 if op.startswith('SUB') else 1)*(val<<16 if op=='ADDT' else val)),t[1],ip,line.strip())
    else:save(dst,None,[],ip,line.strip())
    continue
   if op=='GETD':
    mm=getpat.match(args)
    if mm:
     dst,src,disp=mm.groups();t=state.get(src)
     # read only mapped bytes, not a live-data assertion
     if t:
      v=ptr(t[0]+int(disp or '0',0));save(dst,v,t[1],ip,line.strip())
     else:save(dst,None,[],ip,line.strip())
    continue
   # conservative: invalidate the first destination of unmodeled instructions,
   # except comparisons and stores which do not change destination registers.
   if parts and not op.startswith(('CMP','TST','SET','MSET','NOP')) and re.fullmatch(reg,parts[0]):
    save(parts[0],None,[],ip,line.strip())
 return hits
hits=run()
print('target\taddress_or_id\tinstruction\tregister\ttrace\tdisassembly')
for ip,name,v,dst,trail,line in sorted(hits,key=lambda x:(x[1],x[0])):
 print(f'{name}\t0x{v:08x}\t0x{ip:08x}\t{dst}\t'+','.join(f'{i:08x}' for i in trail)+'\t'+line.replace('\t',' '))
