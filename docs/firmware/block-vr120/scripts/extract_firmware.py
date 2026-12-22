#!/usr/bin/env python3
"""Read-only extractor for this VR-120 ISU image. Never modifies the input."""
import argparse
import hashlib
import json
import re
import struct
import zlib
from pathlib import Path
from lzallright import LZOCompressor, InputNotConsumed

ORIGINAL_HASH = "d1b9a407fbc9aa063401d83caa934f1ad6ac866fe2fdc3dc1dc21e65870f523e"

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def extract(source, output):
    b = source.read_bytes()
    if sha256(b) != ORIGINAL_HASH:
        raise ValueError("Unexpected firmware hash: this extractor is specific to the archived VR-120 image")
    magic, header_size, version = struct.unpack_from("<III", b)
    if (magic, header_size, version) != (0x1176, 124, 1):
        raise ValueError("Unexpected ISU header")
    payload_md5 = hashlib.md5(b[header_size:]).digest()
    if b[108:124] != payload_md5:
        raise ValueError("ISU payload MD5 mismatch")
    info = {"payload_md5": payload_md5.hex(), "original_sha256": sha256(b), "original_size": len(b),
            "header_size": header_size, "isu_format_version": version,
            "version": b[12:44].decode().strip(),
            "customisation": b[44:108].decode().strip()}
    fields = {}
    for name in ("CompSize", "DecompSize", "CompBuffer", "DecompBuffer"):
        n = b.find(name.encode() + b"\x00")
        if n < 8 or struct.unpack_from("<H", b, n-8)[0] != 32:
            raise ValueError(f"DataField not found: {name}")
        fields[name] = {"offset": n-8, "value": struct.unpack_from("<I", b, n+16)[0]}
    info["fields"] = fields
    start = b.find(b"\x1b\x00\x55\xaa")
    csize = fields["CompSize"]["value"]
    usize = fields["DecompSize"]["value"]
    if start < header_size or start+csize > len(b) or usize > 32*1024*1024:
        raise ValueError("Invalid core extent")
    try:
        core = LZOCompressor.decompress(b[start:start+csize], output_size_hint=usize)
    except InputNotConsumed as e:
        core = e.args[1]
    if len(core) != usize:
        raise ValueError(f"Core size mismatch ({len(core)} vs {usize})")
    output.mkdir(parents=True, exist_ok=True)
    (output / "core.bin").write_bytes(core)
    info["core"] = {"compressed_offset": start, "compressed_size": csize,
                    "decompressed_size": len(core), "sha256": sha256(core)}
    # FSH1 occurs once inside the compressed core and again as the real archive.
    a = b.rfind(b"FSH1")
    if a < start+csize:
        raise ValueError("Archive not after core")
    _, size, unknown, index_size = struct.unpack_from("<4sIHI", b, a)
    end = a+10+size
    index_end = a+14+index_size
    if end != len(b) or not a+14 < index_end <= end:
        raise ValueError("Invalid FSH1 extent")
    pos = a+14

    def read(n):
        nonlocal pos
        if n < 0 or pos+n > index_end:
            raise ValueError("Truncated archive index")
        res = b[pos:pos+n]
        pos += n
        return res

    def byte():
        return read(1)[0]

    root_name = read(byte()).rstrip(b"\0")
    if root_name:
        raise ValueError("Unexpected root name")
    paths = set()
    entries = []
    def walk(parents, count):
        for _ in range(count):
            kind = byte()
            name = read(byte()).decode("utf-8")
            if not name or name in (".","..") or not re.fullmatch(r"[a-zA-Z0-9._ -]+", name):
                raise ValueError(f"Unsafe archive component {name!r}")
            parts = parents + (name,)
            if kind == 1:
                if len(parts) > 16:
                    raise ValueError("Archive tree too deep")
                walk(parts, byte())
            elif kind == 0:
                size, offset, csize = struct.unpack("<III", read(12))
                begin = a+10+offset
                if begin < index_end or begin+csize > end or size > 32*1024*1024:
                    raise ValueError(f"Invalid file extent for {parts!r}")
                packed = b[begin:begin+csize]
                if size != csize:
                    d = zlib.decompressobj()
                    data = d.decompress(packed, size+1)
                    if not d.eof or d.unconsumed_tail or d.unused_data:
                        raise ValueError("Invalid zlib member")
                else:
                    data = packed
                if len(data) != size:
                    raise ValueError(f"File size mismatch for {parts!r}")
                rel = "/".join(parts)
                if rel in paths:
                    raise ValueError(f"Duplicate path {rel}")
                paths.add(rel)
                dest = output / "archive" / Path(*parts)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                entries.append({"path": rel, "offset": begin, "size": size,
                                "compressed_size": csize, "sha256": sha256(data)})
            else:
                raise ValueError(f"Invalid entry kind {kind}")
    walk((), byte())
    if pos != index_end:
        raise ValueError(f"Archive index size mismatch ({pos} != {index_end})")
    info["archive"] = {"offset": a, "size_field": size, "index_size": index_size,
                       "file_count": len(entries), "files": entries}
    (output/"manifest.json").write_text(json.dumps(info, indent=2)+"\n")
    return info

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    info = extract(args.source, args.output)
    print(f"Core: {info['core']['decompressed_size']} bytes")
    print(f"Archive: {info['archive']['file_count']} files")
