#!/usr/bin/env python3
"""Verify DMR DPQ dispatch evidence in this exact archived firmware."""
import re
from inspect_external_metadata import OUT, words, cstring, branch_target

GP = 0xb068a378

def w(ip): return words(ip,1)[0]
def eq(ip, x): assert w(ip)==x, hex(ip)
def imm(ip): return (w(ip)>>3)&0xffff
def jump(ip, dest): assert branch_target(ip,w(ip))==dest, hex(ip)
def literal(ip, high, value): assert cstring(GP+(high<<16)+imm(ip))==value
def pair(hi, lo, number):
    assert (imm(hi)<<16 | imm(lo))==number

def main():
    literal(0xb04d144c,0x49,"SetNextAVTransportURI")
    jump(0xb04d146c,0xb04d0250)
    literal(0xb04de8b0,0x4a,"SetNextAVTransportUri")
    assert imm(0xb04de8e8)==16
    assert words(0xb0b31d08+16*4,1)[0]==0xb04df478
    jump(0xb04df5f4,0xb04e1dc8)
    assert imm(0xb04e1dd0)==17
    assert words(0xb0b3347c+17*4,1)[0]==0xb04e2218
    for a,b,n in [(0xb04e22f8,0xb04e2304,0x820801),
                  (0xb04e22fc,0xb04e2308,0x820901),
                  (0xb04e20bc,0xb04e20cc,0x820801),
                  (0xb04e20c0,0xb04e20d0,0x820901),
                  (0xb04e21b4,0xb04e21c0,0x820802),
                  (0xb04e21b8,0xb04e21c4,0x820902)]:
        pair(a,b,n)
    for a in (0xb04e20e8,0xb04e21e0,0xb04e2320,0xb04e23b0):
        jump(a,0xb049ac44)
    literal(0xb04e22e4,0x4a,"dmrCtCmdDpqListAddItem")
    literal(0xb04e2194,0x4a,"%s - Remove items %d to %d")
    literal(0xb04e2374,0x4a,"dmrCtPmsListRemoveByIndex")
    assert words(0xb0b28148,1)[0]==0xb04dafb0
    assert words(0xb0b2815c,1)[0]==0xb04da23c
    for i,dest in enumerate((0xb04db038,0xb04db4b0,0xb04db76c,0xb04db864,0xb04db894)):
        jump(0xb04db024+4*i,dest)
    for a,b,n in [(0xb04db038,0xb04db03c,0x820900),
                  (0xb04db4b0,0xb04db4b4,0x820901),
                  (0xb04db76c,0xb04db770,0x820902),
                  (0xb04db880,0xb04db888,0x820903),
                  (0xb04db894,0xb04db898,0x820902)]:
        pair(a,b,n)
    literal(0xb04db4d4,0x49,"dmruri://")
    literal(0xb04db500,0x49," ")
    jump(0xb04db4e4,0xb0456018)
    jump(0xb04db510,0xb0456018)
    jump(0xb04db518,0xb0477958)
    eq(0xb04db524,0x70000800)
    jump(0xb04db528,0xb04db534)
    jump(0xb04db5b8,0xb047934c)
    jump(0xb04db5f4,0xb0477860)
    jump(0xb04db60c,0xb0477934)
    jump(0xb04db6f4,0xb04da6ec)
    jump(0xb04db7b8,0xb04db9b8)
    jump(0xb04db88c,0xb0478098)
    jump(0xb04db9c4,0xb04da344)
    # The metadata IAM method delegates to underlying interface if present.
    jump(0xb04da254,0xb047d728)
    eq(0xb04da284,0xa3200aa0)
    # Current URI path retained in previous audit.
    jump(0xb04e153c,0xb04e1e10)
    jump(0xb04e2948,0xb049b5ec)
    known={}
    for p in OUT.glob("*excerpts.txt"):
        if p.name.startswith("dmr-queue"): continue
        for _,raw,op,args in re.findall(r"^([0-9a-f]+):\s+([0-9a-f]{8})\s+(\S+)\s*(.*?)\s*$",p.read_text(),re.M):
            if not op.startswith(("B","CALL")): known[int(raw,16)]=op+" "+args
    with (OUT/"dmr-queue-word-excerpts.txt").open("w") as f:
        f.write("Original mapped words; limited relative branch decoder and exact archived annotations.\n")
        for a,b in [(0xb04d1434,0xb04d1474),(0xb04de85c,0xb04de92c),
                    (0xb04df478,0xb04df684),(0xb04e1dc8,0xb04e1e10),
                    (0xb04e1fa4,0xb04e2218),(0xb04e2218,0xb04e23c0),
                    (0xb04e2580,0xb04e259c),(0xb04dafb0,0xb04dba54),
                    (0xb04da23c,0xb04da2ac),(0xb047e868,0xb047e988)]:
            f.write(f"\n=== {a:08x}–{b:08x} ===\n")
            for ip in range(a,b,4):
                x=w(ip); desc=known.get(x,"")
                if x>>24==0xa0 or x&0xff00001f==0xab000014:
                    desc=f"branch {branch_target(ip,x):08x} cond={x&31}"
                f.write(f"{ip:08x} {x:08x} {desc}\n")
    print("Verified SetNext queue dispatch, DPQ command branches and current-URI disconnect path.")

if __name__=="__main__": main()
