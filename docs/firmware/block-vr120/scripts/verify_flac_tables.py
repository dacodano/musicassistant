#!/usr/bin/env python3
"""Check standard FLAC tables in this mapped VR-120 build; read-only."""
import argparse
import json
from pathlib import Path


def crc_table(width, polynomial, element_bytes):
    out = bytearray()
    for i in range(256):
        x = i << (width-8)
        for _ in range(8):
            x = ((x << 1) ^ (polynomial if x & (1 << (width-1)) else 0)) & ((1 << width)-1)
        out.extend(x.to_bytes(element_bytes, 'little'))
    return bytes(out)


def verify(mapped):
    ranges = [(int(f.stem, 16), f.read_bytes()) for f in mapped.glob('*.bin')]
    def read(addr, n):
        for a, raw in ranges:
            if a <= addr and addr+n <= a+len(raw):
                return raw[addr-a:addr-a+n]
        raise ValueError(f'Unmapped range: {addr:#x}+{n}')
    def word(addr):
        return int.from_bytes(read(addr, 4), 'little')
    gp = 0xb01302e8
    r = []
    for offset, width, poly, stride in [(204, 8, 0x07, 1), (200, 16, 0x8005, 4)]:
        address = word(gp + offset)
        expected = crc_table(width, poly, stride)
        r.append({'gp_offset': offset, 'address': hex(address), 'crc_width': width,
                  'polynomial': hex(poly), 'entry_bytes': stride,
                  'length': len(expected), 'matches': read(address, len(expected)) == expected})
    return {'audio_gp': hex(gp), 'crc_tables': r,
            'metadata_header_bit_lengths': [word(gp+i) for i in (148, 152, 156)],
            'streaminfo_bit_lengths': [word(gp+i) for i in range(8, 44, 4)],
            'all_tables_match': all(x['matches'] for x in r)}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mapped', type=Path)
    result = verify(p.parse_args().mapped)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['all_tables_match'] else 1)
