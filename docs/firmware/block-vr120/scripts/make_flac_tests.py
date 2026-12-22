#!/usr/bin/env python3
"""Generate and verify low-level, original diagnostic audio; no device access.
Requires ffmpeg and ffprobe. All paired 16/24-bit samples decode identically.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import random
import struct
import subprocess

RATE = 44100
SECONDS = 8
BLOCKS = (1152, 4096, 8192)


def run(args, data=None):
    return subprocess.run(args, input=data, capture_output=True, check=True).stdout


def pcm():
    rng = random.Random(120)
    pcm16 = bytearray()
    pcm32 = bytearray()
    detailed = bytearray()
    for i in range(RATE * SECONDS):
        t = i / RATE
        # Four 2-second segments: smooth, mixed, random, smooth. Low amplitude.
        for f in (440, 523.25):
            tone = int(1700 * math.sin(2 * math.pi * f * t))
            noise = rng.randint(-2000, 2000)
            if t < 2 or t >= 6:
                sample = tone
            elif t < 4:
                sample = tone + noise // 2
            else:
                sample = noise
            v = sample << 16
            pcm16.extend(struct.pack('<h', sample))
            pcm32.extend(struct.pack('<i', v))
            detailed.extend(struct.pack('<i', v + (rng.randrange(256) << 8)))
    return bytes(pcm16), bytes(pcm32), bytes(detailed)


def streaminfo(path):
    b = path.read_bytes()
    assert b[:4] == b'fLaC' and (b[4] & 127) == 0 and b[5:8] == b'\x00\x00\x22'
    s = b[8:42]
    packed = int.from_bytes(s[10:18], 'big')
    return {'min_block_samples': int.from_bytes(s[0:2], 'big'),
            'max_block_samples': int.from_bytes(s[2:4], 'big'),
            'sample_rate': packed >> 44, 'channels': ((packed >> 41) & 7) + 1,
            'bits': ((packed >> 36) & 31) + 1, 'sample_count': packed & ((1 << 36)-1)}


def make(dest):
    dest.mkdir(parents=True, exist_ok=True)
    raw16, raw32, detail32 = pcm()
    base_hash = hashlib.sha256(raw32).hexdigest()
    cases = [(block, bits, 'paired', 5) for block in BLOCKS for bits in (16, 24)]
    cases += [(4096, 24, 'detail', c) for c in (0, 8)]
    items = []
    for block, bits, kind, compression in cases:
        source = raw16 if bits == 16 else raw32 if kind == 'paired' else detail32
        expected = raw32 if kind == 'paired' else detail32
        fmt = 's16le' if bits == 16 else 's32le'
        name = f'{kind}-{bits}bit-b{block}-c{compression}.flac'
        path = dest / name
        run(['ffmpeg', '-v', 'error', '-f', fmt, '-ar', str(RATE), '-ac', '2', '-i', 'pipe:0',
             '-map_metadata', '-1', '-c:a', 'flac', '-bits_per_raw_sample', str(bits),
             '-compression_level', str(compression), '-frame_size', str(block), '-y', str(path)], source)
        info = streaminfo(path)
        assert info['bits'] == bits and info['sample_rate'] == RATE and info['channels'] == 2
        assert info['max_block_samples'] == block and info['sample_count'] == RATE * SECONDS
        decoded = run(['ffmpeg', '-v', 'error', '-xerror', '-i', str(path), '-f', 's32le', '-acodec', 'pcm_s32le', 'pipe:1'])
        assert decoded == expected, name
        packet_data = json.loads(run(['ffprobe', '-v', 'error', '-select_streams', 'a:0', '-show_packets',
                                      '-show_entries', 'packet=size,duration', '-of', 'json', str(path)]))['packets']
        assert sum(int(x['duration']) for x in packet_data) == RATE * SECONDS
        rates = [int(x['size']) * 8 * RATE / int(x['duration']) / 1000 for x in packet_data]
        items.append({'file': name, 'purpose': kind, 'compression_level': compression, **info,
                      'frames': len(packet_data), 'file_bytes': path.stat().st_size,
                      'max_frame_bytes': max(int(x['size']) for x in packet_data),
                      'frames_over_8192_bytes': sum(int(x['size']) > 8192 for x in packet_data),
                      'mean_audio_kbps': round(sum(int(x['size']) for x in packet_data) * 8 / SECONDS / 1000, 2),
                      'max_frame_kbps': round(max(rates), 2),
                      'decoded_s32_sha256': hashlib.sha256(decoded).hexdigest(),
                      'file_sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
    manifest = {'generator': 'Original deterministic low-level diagnostic PCM', 'ffmpeg_version': run(['ffmpeg', '-version']).decode().splitlines()[0],
                'paired_pcm_sha256': base_hash, 'seconds': SECONDS, 'files': items}
    (dest/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('destination', type=Path)
    make(p.parse_args().destination)
