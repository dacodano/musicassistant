#!/usr/bin/env python3
"""Independently verify the archived VR-120 package and extracted core. Read only."""
import argparse
import binascii
import hashlib
import json
import struct
from pathlib import Path


def crc16(data):
    return binascii.crc_hqx(data, 0xffff) ^ 0xffff


def verify(source, core):
    image = source.read_bytes()
    b = core.read_bytes()
    magic, header_size, version = struct.unpack_from('<III', image)
    if (magic, header_size, version) != (0x1176, 124, 1):
        raise ValueError('Not the expected ISU format')
    stored_md5 = image[108:124].hex()
    calculated_md5 = hashlib.md5(image[header_size:]).hexdigest()
    records = descriptor_ok = payload_ok = 0
    invalid = []
    for p in range(0, len(b)-19, 4):
        if b[p:p+4] != b'\x00\x00\x14\x00':
            continue
        _, next_record, address, offset, length_and_crc = struct.unpack_from('<5I', b, p)
        if next_record != p+20:
            continue
        records += 1
        length = length_and_crc & 0xffff
        if crc16(b[p:p+18]) == int.from_bytes(b[p+18:p+20], 'big'):
            descriptor_ok += 1
        else:
            invalid.append({'descriptor_crc': hex(p)})
        if length < 6 or offset+length > len(b) or struct.unpack_from('<HH', b, offset) != (0x8000, length):
            invalid.append({'data_extent': hex(p)})
            continue
        if crc16(b[offset:offset+length-2]) == int.from_bytes(b[offset+length-2:offset+length], 'big'):
            payload_ok += 1
        else:
            invalid.append({'data_crc': hex(offset)})
    return {'original_sha256': hashlib.sha256(image).hexdigest(),
            'core_sha256': hashlib.sha256(b).hexdigest(),
            'header_md5_offset': '0x6c', 'payload_start': header_size,
            'stored_payload_md5': stored_md5, 'calculated_payload_md5': calculated_md5,
            'md5_matches': stored_md5 == calculated_md5,
            'descriptor_count': records, 'valid_descriptor_crc': descriptor_ok,
            'valid_data_crc': payload_ok, 'crc_errors': invalid,
            'all_checks_pass': stored_md5 == calculated_md5 and records == 3012 and not invalid}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('core', type=Path)
    args = parser.parse_args()
    result = verify(args.source, args.core)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['all_checks_pass'] else 1)
