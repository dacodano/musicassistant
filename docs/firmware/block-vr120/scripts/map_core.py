#!/usr/bin/env python3
"""Identify and reconstruct contiguous memory ranges from verified core records."""
import argparse
import binascii
import csv
import hashlib
import json
import struct
from pathlib import Path

CORE_HASH = "d1caa7e4f2bd5f0913af5ca99c4f1bab5f0ab3f3b292671c46c20dd3c90c71ec"
def crc16(data):
    return binascii.crc_hqx(data, 0xffff) ^ 0xffff

def map_core(core, destination):
    b = core.read_bytes()
    if hashlib.sha256(b).hexdigest() != CORE_HASH:
        raise ValueError("This parser is specific to the archived VR-120 core")
    records = []
    for p in range(0, len(b)-19, 4):
        if b[p:p+4] != b"\x00\x00\x14\x00":
            continue
        _, next_record, address, offset, length_and_crc = struct.unpack_from("<5I", b, p)
        if next_record != p+20:
            continue
        length = length_and_crc & 0xFFFF
        size = length - 6
        if size < 0 or offset+length > len(b) or struct.unpack_from("<HH", b, offset) != (0x8000, length):
            raise ValueError(f"Unmatched core record at 0x{p:x}")
        if crc16(b[p:p+18]) != int.from_bytes(b[p+18:p+20], "big"):
            raise ValueError(f"Descriptor CRC mismatch at 0x{p:x}")
        if crc16(b[offset:offset+length-2]) != int.from_bytes(b[offset+length-2:offset+length], "big"):
            raise ValueError(f"Payload CRC mismatch at 0x{offset:x}")
        records.append((address, offset+4, size, p))
    records.sort()
    if len(records) != 3012:
        raise ValueError(f"Unexpected record count: {len(records)}")
    ranges = []
    for address, offset, size, _ in records:
        if ranges and ranges[-1][1] > address:
            raise ValueError("Overlapping address records")
        if ranges and ranges[-1][1] == address:
            ranges[-1][1] += size
            ranges[-1][2].extend(b[offset:offset+size])
        else:
            ranges.append([address, address+size, bytearray(b[offset:offset+size])])
    destination.mkdir(parents=True, exist_ok=True)
    with (destination/"records.csv").open("w", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["address_candidate", "core_offset", "payload_size", "record_offset"])
        w.writerows([[f"0x{a:08x}", f"0x{o:06x}", s, f"0x{p:06x}"] for a,o,s,p in records])
    manifest = []
    for a,e,data in ranges:
        name = f"{a:08x}.bin"
        (destination/name).write_bytes(data)
        manifest.append({"start": f"0x{a:08x}", "end_exclusive": f"0x{e:08x}",
                         "size": len(data), "file": name,
                         "sha256": hashlib.sha256(data).hexdigest()})
    (destination/"ranges.json").write_text(json.dumps(manifest, indent=2)+"\n")
    print(f"{len(records)} records, {len(ranges)} contiguous ranges, {sum(x[2] for x in records)} mapped payload bytes; {len(records)*2} CRCs verified")
    return records, ranges

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("core", type=Path)
    p.add_argument("destination", type=Path)
    a = p.parse_args()
    map_core(a.core, a.destination)
