#!/usr/bin/env python3
"""Read only: reproduce I2S device lookup and nominal config in this VR-120 build."""
import argparse
import json
from pathlib import Path


def main(mapped):
    ranges = [(int(f.stem, 16), f.read_bytes()) for f in mapped.glob('*.bin')]

    def word(address):
        for base, raw in ranges:
            if base <= address and address + 4 <= base + len(raw):
                return int.from_bytes(raw[address-base:address-base+4], 'little')
        raise ValueError(f'Unmapped word: {address:#x}')

    gp = 0xb01302e8
    table = gp - 0xd54
    rows = []
    for address in range(table, table+12*64, 12):
        kind, instance, pointer = [word(address+i) for i in (0, 4, 8)]
        if not kind:
            break
        rows.append((kind, instance, pointer))
    else:
        raise ValueError('Missing device table terminator')
    ptr, = [p for k,i,p in rows if (k,i)==(0x14,0)]
    base = word(ptr)
    assert (ptr,base) == (0xb012e6bc,0x02017000)
    cfg = {i: word(gp+0x16b24+i) for i in range(0,148,4)}
    # b010051c, argument 0x181 from b01007f4
    mode = 0x181
    cfg[16] = mode & 1
    cfg[20] = (mode >> 1) & 1
    for i in (0,4,8):
        cfg[100+i] = (mode & 0x78) >> 3
        cfg[116+i] = (mode >> 7) & 1
        cfg[132+i] = (mode >> 8) & 1
    # b00fc868..b00fca38. First word can be changed at runtime;
    # evaluate both states set by b0100d54..b0100d88.
    def control(flag):
        c = dict(cfg)
        c[0] = flag
        return (1 | ((c[0]<<5)&0x20) | ((c[4]<<4)&0x10) |
                ((c[8]<<1)&2) | ((c[12]<<7)&0x180) |
                ((c[16]<<3)&8) | ((c[20]<<2)&4) |
                ((c[24]<<6)&0x40) | ((c[28]<<12)&0x3000) |
                ((c[32]<<9)&0x200))
    return dict(audio_gp=hex(gp), device_table=hex(table),
                device_id=hex(0x14), instance=0, device_context=hex(ptr),
                register_base=hex(base), control_register=hex(base+4),
                control_32k_flag_clear=hex(control(0)),
                control_32k_flag_set=hex(control(1)),
                caveat='Static evaluation of mapped initial fields plus observed setup argument, not actual register readout; hardware bit meanings unknown.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mapped', type=Path)
    print(json.dumps(main(p.parse_args().mapped), indent=2))
