#!/usr/bin/env python3
"""Verify firmware clock-tree instruction anchors and reconstruct startup values."""
import argparse
import hashlib
import json
import struct
from pathlib import Path
from map_core import CORE_HASH, crc16

def analyze(mapped, core_path):
    core = core_path.read_bytes()
    assert hashlib.sha256(core).hexdigest() == CORE_HASH
    ranges = [(int(f.stem, 16), f.read_bytes()) for f in mapped.glob("*.bin")]
    # Supplemental, non-linked descriptor omitted by the original contiguous mapper.
    p = 0x4eed14
    magic, nxt, base, offset, lc = struct.unpack_from("<5I", core, p)
    length = lc & 0xffff
    assert (magic, nxt, base, offset, length) == (0x00140000, 0x4ef070, 0x80010000, 0x4eed28, 0x346)
    assert crc16(core[p:p+18]) == int.from_bytes(core[p+18:p+20], "big")
    assert struct.unpack_from("<HH", core, offset) == (0x8000, length)
    assert crc16(core[offset:offset+length-2]) == int.from_bytes(core[offset+length-2:offset+length], "big")
    ranges.append((base, core[offset+4:offset+length-2]))
    def word(address):
        for base, raw in ranges:
            if base <= address and address+4 <= base+len(raw):
                return struct.unpack_from("<I",raw,address-base)[0]
        raise ValueError(f"Unmapped address {address:#x}")

    anchors = {
        0xb00f8590:0xab0120f4, 0xb00f85bc:0xab0131f4,
        0xb00fa9b8:0x03180034, 0xb00fa9d8:0x02180bbd,
        0xb00fa9dc:0xab191b74, 0xb012cd4c:0xac1cb423,
        0xb0453c7c:0x03180034,0xb0453c9c:0x02180bbd,
        0xb0453ca0:0xab3d51b4,0xb04ce6d8:0xac1cb423,
        0x80039684:0xb618c142,0x80010274:0xa0f8ffe0,
        0x800395ac:0x221801f8,0x800395b4:0x22280ff8,
        0x800395b8:0x60000a40,0x800394f8:0x22100ff8,
        0xb00fad1c:0x2227fe05,0xb00fad20:0x32200009,
        0xb00fad30:0x2227f002,0xb00fad34:0x322000c8,
        0xb00fad44:0x2225fffd,0xb00fad54:0x2226fffd,0xb00fad64:0x2223fffd,
        0xb00fad74:0x03100024,0xb00fad78:0x0218000c,0xb00fad7c:0xab18fcf4,
        0xb012cd1c:0xac1cb5c3,0x800396e4:0x27114fe2,
        0x800396fc:0x32200400,0x8003973c:0x52213800,
        0xb00fad84:0x02181804,0xb012cd14:0xac1ca963,
        0x80039540:0x22103ff8,0x80039558:0x32220001,
        0xb00fad98:0x03100014,0xb012cd0c:0xac1cdb03,
        0x80039bd4:0x2227f802,0x80039bec:0x22267ffd,
        0xb00fada4:0x02180014,0xb012cd04:0xac1cc603,
        0x800398d4:0x22103ff8,0x800398d8:0x2227c002,
        0xb00fadbc:0x0310001c,0xb012ccfc:0xac1ccca3,
        0x80039a14:0x2227fe02,0x80039a2c:0x2227f7fd,
        0x80039a40:0x22267ffd,0xb0100d60:0x7223e800,
    }
    for a,v in anchors.items():
        assert word(a)==v, f"Unexpected instruction {a:#x}"
    # System device (6,0) in audio processor table.
    table = 0xb01302e8 - 0xd54
    context = next(word(a+8) for a in range(table,table+64*12,12) if (word(a),word(a+4))==(6,0))
    assert context==0xb012ed60 and word(context)==0x02047100
    assert word(0xb0688df0)==0x02047100
    ref = 0x01770000
    pll = ref*25
    def reg(addr, fields, hz, code, meaning):
        return dict(address=hex(addr),fields=fields,calculated_hz=hz,code=code,meaning=meaning)
    return dict(core_sha256=CORE_HASH, verified_instruction_anchors={hex(k):hex(v) for k,v in anchors.items()},
        supplemental_record_crc16_verified=True,
        system_context=hex(context), app_system_context="0xb0688df0", reference_hz=ref,
        reference_write="b00fa9d8/b0453c9c -> 80039684, context+4; not a measured oscillator",
        arithmetic_helper="80010274 branches to missing ROM 80002270; integer division inferred from callers",
        pll=dict(register="0x02047100", multiplier_bits="8:0", divisor_bits="21:16", startup_multiplier=25,
            startup_divisor=1, calculated_hz=pll, zero_return_flags=[29,30,31],
            generic_synthesis="800393b8..80039528; runtime use not established"),
        startup=[
            reg(0x02047104,{"23:20":1,"13:12":1,"9:8":2},None,"b00face0..b00fad10","unknown auxiliary fields"),
            reg(0x02047130,{"29:28":1},pll//4,"b00fad7c -> 800396b8","system source selector; shares register with unrelated 10-bit field"),
            reg(0x02047108,{"5:0":4,"7":1},pll//4,"800396e0..80039700","system PLL divider"),
            reg(0x02047114,{"26:16":768,"30":1},ref//768,"b00fad88 -> 8003952c","low frequency branch, not proven audio LRCK"),
            reg(0x02047140,{"29:28":0,"7:0":2},ref//2,"b00fad9c -> 80039b60","reference-derived branch; destination unknown"),
            reg(0x02047138,{"10:0":2},ref//2,"b00fada8 -> 800398c0","reference-derived branch; destination unknown"),
            reg(0x02047134,{"29:28":0,"24":0,"5:0":3},ref//3,"b00fadc0 -> 80039994","reference-derived branch; destination unknown"),
        ], theoretical_ratios=[dict(sample_rate_hz=r,ratio_24_576MHz=ref//r,ratio_12_288MHz=ref//2//r)
                             for r in (32000,48000,96000,192000)],
        warning="Ratios are arithmetic only: hardware support, I2S MCLK/BCLK/LRCK mux and external DAC remain unverified. No device I/O.")
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mapped",type=Path);p.add_argument("core",type=Path)
    a=p.parse_args()
    print(json.dumps(analyze(a.mapped,a.core),indent=2))
