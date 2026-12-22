#!/usr/bin/env python3
"""Read-only check of CB -> PMS event mapping and ContentDirectory hooks.

Narrow checks for this exact binary; not a full META disassembler.
"""
import re
from inspect_external_metadata import OUT, words, cstring, branch_target

GP = 0xb068a378

def word(ip):
    return words(ip, 1)[0]

def check(ip, expected):
    assert word(ip) == expected, hex(ip)

def call(ip, dest):
    w = word(ip)
    assert w & 0xff00001f == 0xab000014 and branch_target(ip,w) == dest

def imm(ip):
    return (word(ip) >> 3) & 0xffff

def gp_literal(ip, high, expected):
    addr = GP + (high << 16) + imm(ip)
    assert cstring(addr) == expected
    return addr

def main():
    # ContentDirectory parser and registered callbacks.
    for ip, s in [(0xb04b2760, "ContainerUpdateIDs"), (0xb04b27cc, "SystemUpdateID")]:
        gp_literal(ip, 0x49, s)
    for ip in (0xb04b2764,0xb04b27d0):
        call(ip,0xb04ceb6c)
    for ip in (0xb04b2778,0xb04b27e4):
        call(ip,0xb04bbaec)
    call(0xb04b27f4,0xb04bafd8)
    for ip in (0xb04b27ac,0xb04b2828):
        check(ip,0xa3200aa0)
    assert GP + 0x490000 + imm(0xb04b2790) == 0xb0b22968
    assert GP + 0x490000 + imm(0xb04b280c) == 0xb0b2296c
    for hi, lo, slot, store, cb, addr in [
        (0xb04d69d4,0xb04d69dc,0xb04d69e0,0xb04d69e4,0xb04d6c28,0xb0b22968),
        (0xb04d69ec,0xb04d69f4,0xb04d69f8,0xb04d69fc,0xb04d6b9c,0xb0b2296c)]:
        check(hi,0x0315826d)
        assert imm(hi) << 16 | imm(lo) == cb
        assert GP + 0x490000 + imm(slot) == addr
        check(store,0xb6110024)
    for ip, s in [
        (0xb04d6bd4,"MSCP Event from %s/ContentDirectory/SystemUpdateID: %u\r\n"),
        (0xb04d6c60,"MSCP Event from %s/ContentDirectory/ContainerUpdateIDs: %s\r\n"),
        (0xb04d6c04,"Action is not supported by this implementation."),
        (0xb04d6c90,"Action is not supported by this implementation.")]:
        gp_literal(ip,0x49,s)
    for ip in (0xb04d6c14,0xb04d6ca0):
        assert branch_target(ip,word(ip)) == 0xb04ceb0c
    # CB registration and PMS connect path.
    for hi,lo,site,dest in [(0xb047fea4,0xb047feac,0xb047feb0,0xb0477708),
                             (0xb048091c,0xb048092c,0xb0480930,0xb04777bc)]:
        check(hi,0x021d8245)
        assert imm(hi)<<16 | imm(lo) == 0xb0480360
        call(site,dest)
    gp_literal(0xb04803c0,0x46,"callbackFromCbToCbPl")
    gp_literal(0xb048096c,0x46,"cbPlConnect")
    check(0xb049b95c,0x030d824d)
    assert imm(0xb049b95c)<<16 | imm(0xb049b97c) == 0xb049a434
    call(0xb049b984,0xb04807f0)
    call(0xb04e2a3c,0xb049b718)
    check(0xb047e588,0xc6214122)
    check(0xb047e5c4,0xa3100ca0)
    # Event numbering differs across CB and PMS.
    for ip,n,site in [(0xb0480654,23,0xb048074c),
                      (0xb047ecbc,27,0xb047ecc4),
                      (0xb047f058,27,0xb047f060)]:
        assert word(ip)&0xfff80007==0x02180004 and imm(ip)==n
        call(site,0xb047e53c)
    gp_literal(0xb047ec84,0x46,"cbPlClonePrevNextEntry")
    gp_literal(0xb047f020,0x46,"cbPlCloneEntry")
    check(0xb049a490,0xb6208422) # store message +16 (task ID)
    assert imm(0xb049a48c)==8
    for cmpip,num,branch,dest,out in [
            (0xb049a4d0,23,0xb049a4d4,0xb049a500,24)]:
        assert imm(cmpip)==num
        assert branch_target(branch,word(branch))==dest
        assert imm(dest)==out
    assert imm(0xb049a4f4)==27 and branch_target(0xb049a4fc,word(0xb049a4fc))==0xb049a544
    assert imm(0xb049a544)==23
    check(0xb049a560,0xa520034d)
    call(0xb049a570,0xb049a1c0)
    assert words(0xb0b11cc0+7*4,1)[0]==0xb049c7cc
    call(0xb049caa4,0xb0499eb8)
    # Include original words and known exact annotations for audit.
    known={}
    for p in OUT.glob("*excerpts.txt"):
        if p.name.startswith("content-browser"):
            continue
        for _,w,op,args in re.findall(r"^([0-9a-f]+):\s+([0-9a-f]{8})\s+(\S+)\s*(.*?)\s*$",p.read_text(),re.M):
            if not op.startswith(("B","CALL")):
                known[int(w,16)] = op+" "+args
    with (OUT/"content-browser-word-excerpts.txt").open("w") as f:
        f.write("Raw words, exact previously archived annotations, and checked relative branches.\n")
        for a,b in [(0xb047fe78,0xb047fedc),(0xb0480360,0xb04803d8),
                    (0xb048062c,0xb0480664),(0xb04808d0,0xb0480974),
                    (0xb04807f0,0xb0480888),(0xb047e53c,0xb047e5cc),
                    (0xb047ec44,0xb047ece4),(0xb047efe0,0xb047f080),
                    (0xb049b934,0xb049b98c),(0xb049a434,0xb049a58c),
                    (0xb049ca9c,0xb049cac8),(0xb04b2710,0xb04b2854),
                    (0xb04d69ac,0xb04d6a10),(0xb04d6b9c,0xb04d6cb4)]:
            f.write(f"\n=== {a:08x}–{b:08x} ===\n")
            for ip in range(a,b,4):
                w=word(ip); s=known.get(w,"")
                if w>>24==0xa0 or w&0xff00001f==0xab000014:
                    s=f"branch {branch_target(ip,w):08x} cond={w&31}"
                f.write(f"{ip:08x} {w:08x} {s}\n")
    print("ContentDirectory callback slots, event-23/27 mapping and registrations verified.")

if __name__=="__main__":
    main()
