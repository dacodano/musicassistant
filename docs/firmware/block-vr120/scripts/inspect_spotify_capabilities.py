#!/usr/bin/env python3
"""Read-only evidence for old SDK identity and advertised capabilities.
Print field names only; never print actual client IDs, keys or tokens.
"""
import argparse
import hashlib
import json
import re
import struct
from pathlib import Path
from map_core import CORE_HASH

def inspect(mapped, core):
    assert hashlib.sha256(core.read_bytes()).hexdigest() == CORE_HASH
    ranges = sorted((int(f.stem, 16), f.read_bytes()) for f in mapped.glob("*.bin"))
    def read(address, size):
        for base, data in ranges:
            if base <= address and address + size <= base + len(data):
                return data[address-base:address-base+size]
        raise ValueError(f"Unmapped address {address:#x}")
    def cstring(address, max_len=1024):
        for base, data in ranges:
            if base <= address < base + len(data):
                tail = data[address-base:address-base+max_len]
                end = tail.index(b"\0")
                return tail[:end]
        raise ValueError(hex(address))
    addr = 0xb0ad1c68
    template = cstring(addr)
    fields = [k.decode("ascii") for k in re.findall(rb'"([a-zA-Z_][a-zA-Z0-9_]{1,60})"\s*:', template)]
    assert fields == [
        "status","statusString","spotifyError","version","deviceID","deviceType",
        "remoteName","activeUser","publicKey","brandDisplayName","modelDisplayName",
        "libraryVersion","accountReq","clientID","productID","resolverVersion",
        "groupStatus","tokenType","scope","availability","voiceSupport"]
    strings = {
        0xb0e701cc: b"SpInit",
        0xb0e70fcc: b"invalid max_bitrate:%d",
        0xb0e71de8: b"Capabilities",
        0xb0e732f8: b"Buffer too small for EsdkCapabilities message. Id: (%d), Version: (%d)"
    }
    for a, s in strings.items():
        assert cstring(a) == s
    anchors = {
        0xb0462f30: 0xa3009040, # GP into third parameter
        0xb0462f50: 0x03100221, # +0x44 << 16
        0xb0462f54: 0x0313c780, # +0x78f0 -> template
        0xb0462fc8: 0xab35dc74, # formatting call
        0xb0511e14: 0x032d873d, 0xb0511e20: 0x03280e60, # SpInit wrapper
        0xb0511e50: 0xab0278f4,
        0xb0517710: 0xc6099f22, # config +124
        0xb0517714: 0x72080018, # compare against 3
        0xb0517738: 0x0200002c, # return 5
        0xb051d5c4: 0x0315873d, 0xb051d5cc: 0x0310ef40,
        0xb0525254: 0x030d873d, 0xb0525264: 0x030997c0,
        0xb052523c: 0xabfa48f4, 0xb0525294: 0xabfb59b4,
        0xb053d234: 0xabf3fe94,
    }
    for a, expected in anchors.items():
        assert struct.unpack("<I", read(a,4))[0] == expected, hex(a)
    assert 0xb068a378 + (0x44 << 16) + 0x78f0 == addr
    # Case-insensitive literal search over mapped data, not a feature test.
    needles = ["supported_capabilities", "supported_drm_media_formats",
               "kSpAudioQualityHifi24", "FLAC_FLAC_24BIT", "hifi", "lossless"]
    counts = {term: sum(d.lower().count(term.lower().encode()) for _, d in ranges) for term in needles}
    return {
        "core_sha256": CORE_HASH,
        "zeroconf_response_template": {"address": hex(addr), "field_names": fields,
                "reference": "0xb0462f30..0xb0462fc8"},
        "legacy_config": {"init_wrapper": "0xb0511e0c", "max_bitrate_offset": 124,
                          "maximum_enum_in_legacy_sdk": 3},
        "legacy_capabilities": {"name": "EsdkCapabilities",
                                "message_function": "0xb0525204",
                                "caller": "0xb053d234",
                                "limits": "Serialization path and message name; no proof of Lossless fields, server-side rules or wire payload."},
        "literal_search_counts": counts,
        "instruction_anchors": {hex(a):hex(v) for a,v in anchors.items()},
        "limitations": "Static firmware only. Absence of strings is not proof of absent capability. No device identities or credentials read or exported; no network login or hardware test."
    }
if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mapped",type=Path);p.add_argument("core",type=Path)
    a=p.parse_args()
    print(json.dumps(inspect(a.mapped,a.core),indent=2))
