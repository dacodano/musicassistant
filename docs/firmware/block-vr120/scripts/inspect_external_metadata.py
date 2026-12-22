#!/usr/bin/env python3
"""Read-only external metadata audit for the archived VR-120 META application.

Uses raw mapped bytes, validated relative-branch encoding and the previously
identified schema/table layout. Not a general META disassembler.
"""
import bisect
import csv
import hashlib
import pathlib
import re
import struct

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "analysis"
RANGES = sorted(
    (int(p.stem, 16), p.read_bytes())
    for p in (ROOT / "analysis-output/mapped").glob("*.bin")
)
STARTS = [a for a, _ in RANGES]
APP_START, APP_END = 0xB040B000, 0xB0642164


def read(addr, n):
    i = bisect.bisect_right(STARTS, addr) - 1
    if i < 0:
        return b""
    base, data = RANGES[i]
    if addr + n > base + len(data):
        return b""
    return data[addr - base:addr - base + n]


def cstring(addr):
    return read(addr, 160).split(b"\0")[0].decode("ascii", "replace")


def words(addr, count):
    return struct.unpack("<" + "I" * count, read(addr, 4 * count))


def branch_target(addr, word):
    displacement = (word & 0xFFFFE0) >> 3
    if displacement & 0x100000:
        displacement -= 0x200000
    return (addr + displacement) & 0xFFFFFFFF


def table_rows():
    at = 0xB071197C
    while cstring(words(at - 28, 7)[1]).startswith("netremote."):
        at -= 28
    while True:
        row = words(at, 7)
        name = cstring(row[1])
        if not name.startswith("netremote."):
            break
        yield at, name, row[2]
        at += 28


def handler_candidates(node_id):
    needle = struct.pack("<II", node_id, node_id)
    for base, data in RANGES:
        for m in re.finditer(re.escape(needle), data):
            i = m.start()
            if (base + i) % 4 or i < 4 or i + 24 > len(data):
                continue
            row = struct.unpack_from("<7I", data, i - 4)
            if row[0] != 0:
                continue
            if not any(APP_START <= ptr < APP_END for ptr in row[3:5]):
                continue
            yield base + i - 4, row[3], row[4], row[6]


def put_tsv(name, header, rows):
    with (OUT / name).open("w", newline="") as fp:
        writer = csv.writer(fp, delimiter="\t", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def main():
    core = ROOT / "analysis-output/core.bin"
    assert hashlib.sha256(core.read_bytes()).hexdigest() == (
        "d1caa7e4f2bd5f0913af5ca99c4f1bab5f0ab3f3b292671c46c20dd3c90c71ec"
    )
    verified = 0
    known = {}
    pattern = re.compile(
        r"^([0-9a-f]+):\s+([0-9a-f]{8})\s+(CALLR|B)\s+(?:D1RtP,)?0x([0-9a-f]+)",
        re.M,
    )
    for fp in OUT.glob("*excerpts.txt"):
        if fp.name == "external-metadata-word-excerpts.txt":
            continue
        for ip, word, _, target in pattern.findall(fp.read_text()):
            assert branch_target(int(ip, 16), int(word, 16)) == int(target, 16)
            verified += 1
        for _, word, op, args in re.findall(
            r"^([0-9a-f]+):\s+([0-9a-f]{8})\s+(\S+)\s*(.*?)\s*$",
            fp.read_text(), re.M,
        ):
            if not op.startswith(("B", "CALL")):
                known[int(word, 16)] = op + " " + args
    rows = list(table_rows())
    assert len(rows) == 264
    records = []
    for address, name, node in rows:
        matches = list(handler_candidates(node))
        if not matches:
            records.append((hex(address), name, hex(node), "", "", "", ""))
        for entry, setter, getter, flags in matches:
            records.append((hex(address), name, hex(node), hex(entry), hex(setter),
                            hex(getter), hex(flags)))
    put_tsv("external-metadata-fsapi.tsv",
            ["schema", "name", "id", "handler_candidate", "setter_slot", "getter_slot", "flags"],
            records)
    for node in range(0x10304010, 0x10304070, 0x10):
        hits = list(handler_candidates(node))
        assert len(hits) == 1 and hits[0][1] == 0 and hits[0][2] != 0
    for node in range(0x10304070, 0x103040C0, 0x10):
        assert not list(handler_candidates(node))
    targets = {
        0xB0499EB8: "PMS event dispatcher", 0xB049A58C: "expected SB event",
        0xB049A81C: "internal message helper", 0xB047E53C: "playlist callback forwarder",
        0xB049BD4C: "RSF_NEW_METADATA handler",
        0xB049C7CC: "pass callback event", 0xB04E2A94: "DMR PMS callback",
        0xB04E16E4: "DMR queue type 11", 0xB043071C: "DMR metadata collector",
        0xB046A794: "shared metadata updater", 0xB04E17C8: "DMR property getter",
        0xB049B5EC: "pmsDisconnectAll", 0xB049B6A4: "pmsDisconnect",
        0xB04E1E10: "DMR connect queue insertion", 0xB04E1E94: "DMR disconnect queue insertion",
    }
    refs = []
    for base, data in RANGES:
        if not APP_START <= base < APP_END:
            continue
        for offset in range(0, len(data) - 3, 4):
            word = struct.unpack_from("<I", data, offset)[0]
            if word & 0xFF00001F not in (0xAB000014, 0xA0000000):
                continue
            ip = base + offset
            target = branch_target(ip, word)
            if target in targets:
                context = read(ip - 28, 28)
                refs.append((hex(target), targets[target], hex(ip), hex(word),
                             " ".join(f"{n:08x}" for n in struct.unpack("<7I", context))
                             if len(context) == 28 else ""))
    put_tsv("external-metadata-direct-refs.tsv",
            ["target", "label", "site", "instruction_word", "preceding_seven_words"],
            sorted(refs))
    assert words(0xB0B31D08 + 15 * 4, 1)[0] == 0xB04E12C8
    assert words(0xB0B3347C, 1)[0] == 0xB04E2930
    assert words(0xB0B3347C + 5 * 4, 1)[0] == 0xB04E26C4
    assert words(0xB0B11CC0 + 7 * 4, 1)[0] == 0xB049C7CC
    assert words(0xB0B11CC0 + 13 * 4, 1)[0] == 0xB049BD4C
    assert branch_target(0xB04E2948, words(0xB04E2948, 1)[0]) == 0xB049B5EC
    assert branch_target(0xB04E2704, words(0xB04E2704, 1)[0]) == 0xB049B6A4
    assert branch_target(0xB04E153C, words(0xB04E153C, 1)[0]) == 0xB04E1E10
    actions = []
    for lo, hi in [(0xB0B24000, 0xB0B24600), (0xB0B304D0, 0xB0B30778)]:
        data = read(lo, hi-lo)
        if not data:
            # One address range may be split across records.
            for base, chunk in RANGES:
                if base <= lo < base + len(chunk):
                    data = chunk[lo-base:hi-base]
                    break
        for m in re.finditer(rb"[\x20-\x7e]{3,}\x00", data):
            actions.append((hex(lo + m.start()), m.group()[:-1].decode()))
    put_tsv("external-metadata-upnp-strings.tsv", ["address", "literal"], actions)
    with (OUT / "external-metadata-word-excerpts.txt").open("w") as fp:
        fp.write(f"Relative branch decoder agreed with {verified} archived instructions.\n")
        fp.write("Unannotated words are not decoded. Exact instruction words are reused from prior excerpts.\n")
        for lo, hi in [(0xB04D13F4,0xB04D1474),(0xB04DE92C,0xB04DE9FC),
                       (0xB04E12C8,0xB04E1648),(0xB04E1E10,0xB04E1EE0),
                       (0xB04E26C4,0xB04E272C),(0xB04E2930,0xB04E2A38),
                       (0xB049B5EC,0xB049B718),(0xB049CA9C,0xB049CAB8),
                       (0xB04804B0,0xB0480754),(0xB047E53C,0xB047E5CC)]:
            fp.write(f"\n=== {lo:08x}–{hi:08x} ===\n")
            for ip in range(lo, hi, 4):
                word = words(ip, 1)[0]
                desc = known.get(word, "")
                if word >> 24 == 0xA0 or word & 0xFF00001F == 0xAB000014:
                    op = "CALLR" if word >> 24 == 0xAB else f"B(cond={word & 31})"
                    desc = f"{op} {branch_target(ip, word):08x}"
                fp.write(f"{ip:08x} {word:08x} {desc}\n")
    print(f"{len(rows)} schema nodes; {len(records)} audit rows; {len(refs)} direct-reference candidates; "
          f"{verified} branch-disassembly comparisons")


if __name__ == "__main__":
    main()
