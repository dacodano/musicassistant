#!/usr/bin/env python3
"""Verify the original embedded Spotify SDK's format/bitrate selector, offline."""
import argparse
import hashlib
import json
import struct
from pathlib import Path
from map_core import CORE_HASH

def inspect(mapped, core_path):
    core = core_path.read_bytes()
    assert hashlib.sha256(core).hexdigest() == CORE_HASH
    ranges = [(int(f.stem, 16), f.read_bytes()) for f in mapped.glob("*.bin")]
    def read(address, n):
        for base, raw in ranges:
            if base <= address and address+n <= base+len(raw):
                return raw[address-base:address-base+n]
        raise ValueError(f"Unmapped address {address:#x}")
    def word(address):
        return struct.unpack("<I", read(address,4))[0]
    strings = {
        0xb0e6ee30: "HEAD-v3.103.26-g83b3d450",
        0xb0e6fff8: "SpPlaybackSetBitrate",
        0xb0e6ebe4: "bitrate > kSpPlaybackBitrateDefault",
        0xb0e70fcc: "invalid max_bitrate:%d",
        0xb0e73928: "Error in internal vorbis decoder: %d",
        0xb0e7248c: "Unsupported audio format: channels=%d sample_rate=%d r=%d",
        0xb0e6e1e8: "on_audio_data",
    }
    for a,s in strings.items():
        assert read(a,len(s))==s.encode(), f"Unexpected string {a:#x}"
    anchors = {
        0xb0511350:0x020fffc0,0xb0511360:0xab023874,
        0xb0515aac:0x72300018,0xb0515ab0:0xa0000ab2,
        0xb0515abc:0x0210001c,0xb0515ad0:0xb6311f22,
        0xb0515c04:0x0200000c,0xb0517714:0x72080018,
        0xb0517730:0x03087e60,0xb0517738:0x0200002c,
        0xb050891c:0x72100008,0xb0508934:0x72200000,
        0xb0508ae0:0x72100018,0xb0508b00:0x72200010,
        0xb0508b1c:0x72100010,0xb0508b3c:0x72200008,
        0xb050897c:0x72200048,0xb0508980:0xa00000f4,
        0xb0508984:0x02200004,0xb0508988:0xa52061ad,
        0xb05089a4:0x840404a0,
        0xb05089a8:0xa00002c0,0xb05089ac:0xa0000120,
        0xb05089b0:0xa00001c0,0xb05089b4:0xa0000320,
        0xb05089b8:0xa0000180,0xb05089bc:0xa00000a0,
        0xb05089c0:0xa0000200,0xb05089c4:0xa0fffe00,
        0xb05089c8:0xa0000400,0xb05089cc:0xa0000320,
        0xb05089d0:0x02200504,0xb05089e8:0x02200a04,
        0xb0508a00:0x02200304,0xb0508a18:0x02200804,
        0xb0508a30:0x02200184,0xb0508a48:0x022000c4,
        0xb0508b60:0x73180008,0xb0508b68:0x73180010,
        0xb0508b70:0x02000a04,0xb0508b78:0x02000304,
        0xb0508b80:0x02000504,0xb0527b18:0x0309c940,
        0xb0520cac:0x72200010,0xb0520cb8:0x72256220,
        0xb0520ce0:0x03092460,0xb0520cec:0x0337fe7e,
        0xb05277bc:0x73100010,0xb05277d0:0x52208400,
        0xb04fecf4:0x0225827d,0xb04fecf8:0x0227f900,
        0xb04fed04:0xa527e8ec,0xb04fed20:0x8e183024,0xb04fed38:0xab097634,
        0xb0511c44:0xab01e954,0xb05159b0:0xc81087c8,0xb05159b8:0xb81087e8,
        0xb05159dc:0xabf84714,0xb0506370:0x031e6180,0xb050637c:0xb81087e8,
        0xb0506384:0xb628c544,0xb05062d0:0xc6214022,0xb05062dc:0xc6214122,
        0xb0520ecc:0x5638c464,0xb0520f00:0xabf25bd4,
        0xb0505a84:0xc6014122,0xb0505ab0:0xc6014122,0xb0505ac8:0xa3200aa0,
        0xb0500104:0xc621c042,0xb0500110:0x72200010,
        0xb0500124:0x52210440,0xb050012c:0x52298400,
        0xb0500138:0xab457714,0xb050013c:0xb3295242,
        0xb050014c:0x52210640,0xb0500168:0xc620c022,0xb050016c:0xb62082a3,
        0xb0500170:0xc620c1a3,0xb0500174:0xb62082c3,0xb050017c:0x52218600,
        0xb0500180:0xb3215242,0xb050018c:0x022000a4,0xb0500190:0xa5201329,
        0xb05001b8:0xc621c142,0xb05001bc:0xb6218042,0xb05001f4:0xabfe55f4,
        0xb04fccb0:0xa0e8e1a0,0xb04ce8e8:0xac187a23,
        0xb01087cc:0x02200104,0xb01087d0:0x10210400,
        0xb0108850:0xb62082c3,0xb0108868:0xb620c2a3,
        0xb01088ac:0x52214600,0xb01088b0:0xb3219222,
        0xb0100db4:0xa7201329,0xb0100dd0:0x722000a0,0xb0100e0c:0xa0fe6b20,
    }
    for a,v in anchors.items():
        assert word(a)==v, f"Unexpected instruction {a:#x}"
    formats = ["OGG_VORBIS_96","OGG_VORBIS_160","OGG_VORBIS_320",
               "MP3_256","MP3_320","MP3_160","MP3_96","MP3_160_ENC","AAC_24","AAC_48"]
    # Decode the entire jump table and immediate in each case.
    table=[]
    for i,name in enumerate(formats):
        pc=0xb05089a8+4*i
        op=word(pc)
        assert op & 0xff00001f == 0xa0000000
        disp=(op>>5)&0x7ffff
        if disp&0x40000:disp-=0x80000
        dest=pc+disp*4
        value=(word(dest)>>3)&0xffff
        table.append(dict(format_id=i,public_format_name=name,case_target=hex(dest),nominal_kbps=value))
    assert [r["nominal_kbps"] for r in table]==[96,160,320,256,320,160,96,0,24,48]
    fsb_tables=[]
    for base in (0xb0689a70,0xb012f9e0):
        names=[]
        for i in range(36):
            address=word(base+i*4)
            names.append(read(address,64).split(b"\0")[0].decode("ascii"))
        assert [names[i] for i in (0,19,20,35)] == [
            "FSB_TYPE_INVALID","FSB_TYPE_DATA_MP3","FSB_TYPE_DATA_PCM","FSB_TYPE_DATA_FLAC"]
        fsb_tables.append(dict(base=hex(base),names=names))
    assert fsb_tables[0]["names"] == fsb_tables[1]["names"]
    return dict(core_sha256=CORE_HASH, sdk_version="3.103.26-g83b3d450",
        string_anchors={hex(k):v for k,v in strings.items()},
        instruction_anchors={hex(k):hex(v) for k,v in anchors.items()},
        bitrate_setting=dict(wrapper="0xb0511328",implementation="0xb0515a6c",
            max_enum=3,zero_default_maps_to=3,out_of_range_return=1,
            separate_init_limit="0xb0517710..0xb051773c", separate_init_out_of_range_return=5),
        format_table=dict(code="0xb0508978..0xb0508a5c",max_format=9,unknown_nominal_kbps=0,
            cases=table, public_modern_flac_ids=[16,22],
            warning="Nominal bitrate mapping, not proof all these codecs decode. Preference scan explicitly tests Vorbis IDs 0/1/2."),
        internal_decoder=dict(vorbis_error_log="0xb0527b18",format_guard="0xb0520c90..0xb0520cf0",
            conditional_expected_channels=2,conditional_expected_sample_rate_hz=44100,
            decoder_bookkeeping="0xb05277bc..0xb05277dc advances 4 bytes per sample slot; internal representation, not proof of output precision",
            unresolved="Numerical sample alignment, effective precision and complete downstream route remain unverified."),
        pcm_handoff=dict(registration="0xb04fed38",callback="0xb04fff20",
            callback_slot=1,callback_table_base="0xb0e7cc30",
            dispatcher="0xb0505a78",decoder_call="0xb0520f00",
            stereo_scalar_sample_bytes=4,stereo_frame_bytes=8,
            mono_to_stereo_duplicate=True,packet_type=20,packet_type_name="FSB_TYPE_DATA_PCM",
            packet_type_offset=38,payload_length_offset=36,
            rate_from_format_offset=4,queue_dispatch="0xb05001f4",
            fsb_tables=fsb_tables,normal_flac_write="0xb0108798",
            receiver_type_check="0xb0100dd0",
            warning="32-bit storage slots are not proof of 24-bit precision, matching numerical alignment or physical output. The entire route between callback and I2S has not been traced."),
        official_last_legacy_pcm_sdk="3.166.69",
        external_sources=[
            "https://developer.spotify.com/partner/documentation/commercial-hardware/implementation/changelog",
            "https://docs.rs/librespot-protocol/latest/librespot_protocol/metadata/audio_file/enum.Format.html"
        ],
        official_changelog_24bit_flac_request_version="3.204.105",
        warning="No patch, protocol traffic, content retrieval, authentication changes or hardware test.")
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mapped",type=Path);p.add_argument("core",type=Path)
    a=p.parse_args()
    print(json.dumps(inspect(a.mapped,a.core),indent=2))
