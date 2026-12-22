#!/usr/bin/env python3
"""Read-only reconstruction of playback tables for FS2026-0500-0792.2.14.24."""
import argparse
import json
from pathlib import Path


def extract(mapped):
    ranges = sorted((int(f.stem, 16), f.read_bytes()) for f in mapped.glob('*.bin'))

    def tail(addr):
        for base, raw in ranges:
            if base <= addr < base + len(raw):
                return raw[addr-base:]
        raise ValueError(f'Unmapped address {addr:#x}')

    def word(addr):
        value = tail(addr)[:4]
        if len(value) != 4:
            raise ValueError(f'Truncated word at {addr:#x}')
        return int.from_bytes(value, 'little')

    def string(addr):
        return tail(addr).split(b'\0', 1)[0].decode('utf-8', errors='replace')

    def words(addr, count):
        return [word(addr + i*4) for i in range(count)]

    schema = []
    for i in range(19):
        addr = 0xb071197c + 28*i
        row = words(addr, 7)
        schema.append(dict(address=hex(addr), name=string(row[1]),
                           id=hex(row[2]), raw=list(map(hex, row))))
    handlers = []
    by_id = {int(r['id'], 16): r['name'] for r in schema}
    for i in range(13):
        addr = 0xb0ad9244 + 28*i
        row = words(addr, 7)
        assert row[1] == row[2]
        handlers.append(dict(address=hex(addr), id=hex(row[1]), name=by_id.get(row[1]),
                             setter_candidate=hex(row[3]), getter=hex(row[4]),
                             raw=list(map(hex, row))))
    assert [r['getter'] for r in handlers[2:7]] == [
        '0xb0469c24', '0xb046982c', '0xb04697dc', '0xb046978c', '0xb04699fc']
    assert all(r['setter_candidate'] == '0x0' for r in handlers[:10])

    def names(addr, count):
        return [dict(id=i, pointer=hex(ptr), name=string(ptr))
                for i, ptr in enumerate(words(addr, count))]

    pms = names(0xb0b124c0, 38)
    assert 'TRACK_INFO_UPDATED' in pms[23]['name']
    assert 'METADATA_UPDATED' in pms[33]['name']
    dmr = names(0xb0b31e3c, 10)
    assert 'MEDIA_INFO' in dmr[5]['name']

    lang = {}
    for locale, index in [('en', 0), ('de', 5)]:
        table = word(0xb06c98d0 + 4*index)
        lang[locale] = dict(table=hex(table), labels={
            hex(i): string(word(table + 4*i)) for i in (0x81, 0x1c0, 0x1c1)})
    anchors = {hex(a): hex(word(a)) for a in
               (0xb06ba378, 0xb06ba394, 0xb06ba3c8, 0xb06ba3f0, 0xb06ba418)}
    return dict(schema=schema, handlers=handlers, pms_events=pms,
                dmr_events=dmr, dmr_queue_dispatch=list(map(hex, words(0xb0b3347c, 17))),
                language_labels=lang, display_descriptor_anchors=anchors,
                dmr_literals={hex(a):string(a) for a in (0xb06b9f34, 0xb06b9f3c, 0xb06b9f48)})


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mapped', type=Path)
    print(json.dumps(extract(p.parse_args().mapped), indent=2, ensure_ascii=False))
