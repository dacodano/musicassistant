#!/usr/bin/env python3
"""Statically reconstruct FS2026 I2S registers. No hardware I/O or patching."""
import argparse
import hashlib
import json
import struct
from pathlib import Path
from map_core import CORE_HASH, crc16


def decode(mapped, core_path):
    ranges = [(int(f.stem, 16), f.read_bytes()) for f in mapped.glob("*.bin")]
    core = core_path.read_bytes()
    if hashlib.sha256(core).hexdigest() != CORE_HASH:
        raise ValueError("Unexpected core hash")

    def word(address):
        for base, raw in ranges:
            if base <= address and address + 4 <= base + len(raw):
                return int.from_bytes(raw[address-base:address-base+4], "little")
        return None

    # Compare anchor instructions with the disassembly used for this analysis.
    anchors = {
        0xb01007f4: 0x02180c0c, # setup argument 0x181
        0xb0100d60: 0x7223e800, # CMP rate, 32000
        0xb0100d84: 0xb6110024, # store flag in cfg
        0xb00fc8ac: 0x52108a00, # shift cfg[0] by five
        0xb00fc8d0: 0x22100100, # mask 0x20
        0xb00fca38: 0xb6208122, # store control word at base+4
        0xb00fcacc: 0xb6208022, # clear lane enable
        0xb00fd2ac: 0x32200008, # set lane enable
        0xb00fd404: 0x32200020, # pulse lane bit 2
        0x80032048: 0x03180034, # lookup device id 6
        0x80031d10: 0x23101ff8, # 10-bit clock code
        0x80031d2c: 0x2227fbfd, # clear bit 23
        0x80031d58: 0x32200401, # set bit 23
    }
    for a, code in anchors.items():
        assert word(a) == code, f"Unexpected instruction at {a:#x}"

    gp = 0xb01302e8
    table = gp - 0xd54
    devices = {}
    for a in range(table, table+64*12, 12):
        kind, instance, ptr = (word(a+i) for i in (0, 4, 8))
        if not kind:
            break
        devices[kind, instance] = ptr
    ptr = devices[0x14, 0]
    base = word(ptr)
    sys_ptr = devices[6, 0]
    sys_base = word(sys_ptr)
    assert (ptr, base, sys_ptr, sys_base) == (0xb012e6bc, 0x02017000, 0xb012ed60, 0x02047100)

    cfg_base = gp + 0x16b24
    cfg = {i: word(cfg_base+i) for i in range(0, 276, 4)}
    # Missing words are covered by a CRC-verified type-4 region descriptor.
    # This is strongly consistent with zero-fill/BSS; the loader has NOT
    # been decompiled to confirm the semantics. Preserve both interpretations.
    record_off = 0x411348
    magic, next_off, addr, size, payload, length_crc = struct.unpack_from("<6I", core, record_off)
    assert (magic, next_off, addr, size, payload, length_crc & 0xffff) == (
        0x00180004, 0x411360, cfg_base+148, 112, 0x4499b0, 6)
    assert crc16(core[record_off:record_off+22]) == int.from_bytes(core[record_off+22:record_off+24], "big")
    assert core[payload:payload+4] == b"\x04\x80\x06\x00"
    assert crc16(core[payload:payload+4]) == int.from_bytes(core[payload+4:payload+6], "big")
    assert [i for i,v in cfg.items() if v is None] == list(range(148,260,4))
    # b010051c: argument 0x181, first three lane configs only.
    mode = 0x181
    cfg[16], cfg[20] = mode&1, (mode>>1)&1
    for j in (0,4,8):
        cfg[100+j], cfg[116+j], cfg[132+j] = (mode>>3)&15, (mode>>7)&1, (mode>>8)&1

    def field(bit, width, offset, meaning="unidentified"):
        return dict(lsb=bit, width=width, mask=hex(((1<<width)-1)<<bit), config_offset=offset, meaning=meaning)

    common = [
        field(0,1,None,"set by packer; toggled 0 then 1 during restart"),
        field(1,1,8), field(2,1,20), field(3,1,16), field(4,1,4),
        field(5,1,0,"set iff PCM rate equals 32000 Hz; exact electrical function unconfirmed"),
        field(6,1,24), field(7,2,12), field(9,1,32), field(12,2,28),
    ]
    def bank_a(j):
        return [field(1,1,132+j),field(3,1,116+j),field(4,4,100+j),
                field(8,1,8,"shared with common register bit 1"),field(9,1,84+j),
                field(10,1,68+j),field(11,1,52+j),field(12,1,36+j)]
    def bank_b(j):
        return [field(0,1,260+j),field(1,1,244+j),field(2,1,228+j),
                field(8,1,212+j),field(9,1,196+j),field(10,1,180+j),field(11,1,164+j)]

    def pack(fields, c, assume_zero=False):
        value, unknown = 0, 0
        for f in fields:
            offset = f["config_offset"]
            mask = int(f["mask"],16)
            v = 1 if offset is None else c[offset]
            if v is None:
                if not assume_zero:
                    unknown |= mask
                continue
            value |= (v << f["lsb"]) & mask
        return dict(known_value=hex(value),unknown_mask=hex(unknown))

    common_states = {}
    for flag in (0,1):
        common_states["32k_flag_"+str(flag)] = pack(common, cfg | {0:flag})
    assert common_states["32k_flag_0"]["known_value"] == "0x159"
    assert common_states["32k_flag_1"]["known_value"] == "0x179"
    lanes = []
    for i in range(4):
        a,b = bank_a(4*i),bank_b(4*i)
        av = pack(a,cfg)
        lanes.append(dict(index=i, config_a_address=hex(base+0x84+i*0x20),
                          config_a_fields=a, config_a_packed=av,
                          config_a_enabled=hex(int(av["known_value"],16)|1),
                          config_b_address=hex(base+0x8c+i*0x20),
                          config_b_fields=b, config_b_packed=pack(b,cfg),
                          config_b_if_type4_zero_fill=pack(b,cfg,True),
                          status_address=hex(base+0x88+i*0x20)))
    assert [x["config_a_packed"]["known_value"] for x in lanes] == ["0x140a"]*3+["0x144a"]
    assert [x["config_b_if_type4_zero_fill"]["known_value"] for x in lanes] == ["0x1","0x0","0x0","0x0"]

    return dict(
        firmware_core_sha256=CORE_HASH, instruction_anchors={hex(k):hex(v) for k,v in anchors.items()},
        i2s_context=hex(ptr),i2s_base=hex(base), config_base=hex(cfg_base),
        config_size=276, config_after_mode_0x181={str(k):v for k,v in cfg.items()},
        inferred_zero_fill=dict(descriptor_offset=hex(record_off),type="0x4",address=hex(addr),bytes=size,
                                payload_offset=hex(payload),descriptor_and_payload_crc16_valid=True,
                                confidence="probable; loader semantics not verified"),
        common_address=hex(base+4),common_fields=common,common_states=common_states,lanes=lanes,
        lane_bit0="cleared during stop and set during successful start (b00fcab8, b00fd2a8)",
        lane_bit2="pulsed high then low after queue cleanup (b00fd3c4); exact hardware effect unknown",
        status_bit0="tested at base+0x88 in b00fcb3c; increments separate counter, then writes zero",
        init_offsets=dict(note="Fourth bank offset differs in init vs pack/start; do not normalize.",
                          family_offsets=[hex(n) for n in (0x80,0xa0,0xc0,0x100)],
                          plus_0x10_initial_sequence=["0xf07","0x0"],
                          common_plus_8_sequence=["0x1","0xfffffffe"]),
        system_context=hex(sys_ptr),system_base=hex(sys_base),
        i2s_system_setup=[
            dict(address=hex(sys_base+0x50),bits="21:20",value="3",code="80039d1c -> 80039ee4",meaning="I2S device-id-specific routing/configuration, physical effect unknown"),
            dict(address=hex(sys_base+0x60),bits="21:20",value="1",code="8003a368 -> 8003a538",meaning="I2S device-id-specific enable/setup, physical effect unknown"),
        ],
        shared_clock_candidate=dict(address=hex(sys_base+0x30),value_bits="17:8",mask="0x0003ff00",
                                    gate_bit=23,gate_mask="0x00800000",write_sequence="clear bit23, replace bits17:8, set bit23",
                                    code="80031cdc..80031d6c",read_code="80031dd4..80031e04",
                                    selection_codes=["0","0x22c","0x2f5","0x300","0x355","0x359"],
                                    warning="Shared multi-client system service (25 slots). Not proven to be an audio PLL or sample-rate divider."),
        caveat="No hardware register readout; values from static evaluation, not measurements. Unassigned bits are not established reserved bits."
    )


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mapped",type=Path)
    p.add_argument("core",type=Path)
    a=p.parse_args()
    print(json.dumps(decode(a.mapped,a.core),indent=2))
