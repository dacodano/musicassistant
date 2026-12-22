# External metadata without restarting the stream – VR-120 (2026-12-16)

Scope: original archived FS2026-0500-0792.2.14.24.EX81323-1A9, not all Frontier
Silicon products. No device requests, no binary edits, no Stable or DEV writes.
This is static reverse engineering. The old full META disassembler is not
present in the current environment; the new script reads verified mapped bytes,
uses a limited relative branch decoder independently checked against 866
previously archived disassembly instructions, and reuses exact non-branch
instruction word annotations when present. It is not a full disassembler or
complete indirect-call graph.

## 1. FSAPI namespace and handlers

A contiguous schema from 0xb0710b7c to 0xb071285c contains 264 28-byte
netremote entries. `external-metadata-fsapi.tsv` enumerates all names and searches
all mapped ranges for the repeated ID/ID handler pattern, including the two
code slots previously identified as setter/getter. There are 265 output rows,
184 matching handler candidates (one name has two), 92 with non-zero setter
slots. These are pattern-based candidates, not a proof of runtime registration.

All six implemented play.info fields have exactly one matching handler and
zero setter slot:

| Node | ID | Handler | Setter | Getter |
|---|---|---|---|---|
| name | 10304010 | b0ad927c | 0 | b0469c24 |
| text | 10304020 | b0ad9298 | 0 | b046982c |
| duration | 10304030 | b0ad9324 | 0 | b046987c |
| artist | 10304040 | b0ad92b4 | 0 | b04697dc |
| album | 10304050 | b0ad92d0 | 0 | b046978c |
| graphicuri | 10304060 | b0ad92ec | 0 | b04699fc |

Description, albumdescription, artistdescription, providername, providerlogouri
(IDs 10304070 through 103040b0) occur in the generic schema, but have no
matching handler under this pattern in the mapped image. Notificationmessage
(10315000) also has zero setter at b0ad9308; multiroom.group.name and
multiroom.group.streamable similarly have zero setter. sys.info.dmruuid is a
getter. The navigation currenttitle and context.refresh names have no match.
No direct writable track-metadata node was found. Other nodes are unrelated to
the current DMR track; do not write debug/system/group controls as experiments.

## 2. UPnP action inventories and current URI connection path

`external-metadata-upnp-strings.tsv` includes the action/response literal
cluster at b0b24000..b0b24600 and DMR action/log cluster at b0b304d0..b0b30778.
They expose standard AVTransport actions (including current URI, next URI,
seek, next, play, pause, stop, media/position info); no dedicated metadata-only
action is present in those clusters. The image additionally has X_DLNA_SeekTime
in the seek-mode vocabulary, device descriptor fsns:X_Features, and
fsns:X_audSyncProtocolID. None is a proven track metadata setter. The Microsoft
MediaReceiverRegistrar string belongs to the UPnP client discovery area, not
evidence of an external DMR metadata setter. Full runtime SCPD still needs
read-only inspection on the physical unit.

**Current URI route (new evidence):**
- SOAP action literal SetAVTransportURI b0b24238 referenced at b04d140c;
  string comparison then CALLR b04d0588 at b04d142c.
- Upper DMR SetAVTransportUri log b0b3055c referenced at b04de980. The routine
  b04de92c allocates upper message 15 at b04de9b8–bc and stores two strings.
  Dispatch table b0b31d08[15] = b04e12c8.
- On successful setup, b04e153c calls b04e1e10. That constructs lower message
  type 0 (b04e1e18), copies both fields, and queues it at b04e1e54.
- Lower DMR table b0b3347c[0] = b04e2930. The routine has original log label
  dmrCtCmdConnect (b0b33574 computed at b04e29fc) and calls b049b5ec at
  b04e2948. b049b5ec has original pmsDisconnectAll literal b0b11c2c
  (address computed at b049b620). It loops in b049b654–b049b678 over prior
  contexts, invokes b049a8d0/b0499f58/b049b2c4, then resets state.
- The upper path can additionally call b04e1e94 at b04e147c; this enqueues
  lower type 5. Lower table slot 5 = b04e26c4, which calls b049b6a4 at
  b04e2704 conditionally when a context exists. Original log pmsDisconnect
  b0b11c7c is referenced at b049b6e0.

This explicitly demonstrates why using SetAVTransportURI merely to change
DIDL is not a reliable in-place update: the normal accepted connection setup
has a disconnect-all path. No same-URI metadata-only short circuit has been
identified. This does not claim that every possible input reaches that branch
or that every disconnect is necessarily audible.

## 3. TRACK_INFO_UPDATED vs RSF_NEW_METADATA

Confirmed earlier: PMS event 23 TRACK_INFO_UPDATED reaches DMR queue type 11,
then upper MEDIA_INFO, application event 0xf05 and metadata collector
b043071c. That reads title/artist/album from DMR property getter b04e17c8 and
calls b046a794 at b0430878. The main DMR screen uses a private title buffer;
artist and album have their own INFO-page callbacks. Therefore feeding an
arbitrary new name into a generic FSAPI store (even if it were possible)
would not necessarily refresh the DMR-private title or artwork.

PMS task dispatch b0b11cc0 maps task 8 to b049c7cc, task 14 to b049bd4c.
Task 8 handles callback events 21/22 separately and branches other numbers
to b049ca9c -> b0499eb8 at b049caa4. This is a generic internal event pass-through
and not an external API. The identified direct branch-call scan finds 20
sites calling/tail-branching to b0499eb8; event 33 is directly materialized
at b049be10 (word 0218010c) then sent at b049be18. The DMR callback switch has
no event-33 branch (see playback-code-excerpts.txt b04e2b00–b04e2bc8).
Consequently RSF_NEW_METADATA/ICY data does not traverse the same DMR display
bridge as event 23.

New lead upstream of event 23: content browser/playlist callback
`callbackFromCbToCbPl` (original label b0aecb7c) at b048052c–b0480660 has
branches logging Items ready (b0aec9b8) and Items not ready (b0aec9ec).
b0480654 materializes D0Ar2=0x17, then goes to b048074c CALLR b047e53c,
an indirect playlist callback forwarder. This is a concrete internal
event-23 producer candidate connected to playlist/content readiness, not a
network entry point. Registration of its indirect callback and delivery into
the PMS task are not completely proven. Another literal 0x17 at b0470424
tail-branches to b046fffc; its numbering domain is unproven, so it is not
counted as a track-info producer. Indirect call edges may be missing.

## 4. Integration audit – Music Assistant

Read-only review of covela-saticon/musicassistant branch
covela-dev-gapless-source at ff11112ff7bf2daa402f540cfd37947dc6becd56:
- gapless_source.py blob b646f1018a26d143b174f18eeeed95c0b8ec3b5d,
  _precue_metadata L474, _confirm_precue L515, SetNext L557,
  confirmation L617, candidate preparation L663. It sends full DIDL
  ahead of the actual transition when complete Soloist queue metadata exists.
  It cannot expose new audio before Soloist supplies it; it does not claim
  independent current-track display refresh.
- player.py blob 11d98d438412a71d02377da903cdba52a9d6aaa5: initial URI L397,
  old same-URI refresh explicitly disabled L408–410. The residual experiment
  L864 uses the same potentially disruptive transport action. Leave disabled.
- upnp.py blob 52ebcdf09a4fb7969c2d855c82184041ff86c017: full DIDL metadata
  for musicTrack and audioBroadcast. This is consistent with the parsed
  fields, but does not itself generate a track-change event.

Do not re-enable same-URI refresh, force ICY into FLAC, spoof a different
source mode or invent a FSAPI setter. Independent metadata update is not
currently supported by a verified external command. Keep pre-cue opt-in
and the existing audio path unchanged. Practical next test: read device
description and service SCPDs, compare action lists with this audit, capture
GetMediaInfo/GetPositionInfo and read-only FSAPI fields around next-URI
transition, GET/EOF and actual audio; do not use speculative settings.

## Reproduction and integrity

Run from the existing firmware Git project:
`python scripts/inspect_external_metadata.py`.
Outputs are schema/action inventories, direct-reference candidates and
selected raw instruction words. It asserts the archived core SHA-256,
known table entries, six null setter slots, and the connect/disconnect
branch targets. The original ISU verifies against SHA256SUMS. No device
access. No full indirect-call analysis, dynamic registration inventory or
on-device proof; conclusion limited to externally verified paths.

## Follow-up correction
See [content-browser-metadata.md](content-browser-metadata.md): the
CB playlist event 23 at b0480654 translates to PMS event 24
(CONNECT_COMPLETE), NOT TRACK_INFO_UPDATED. CB event 27 emitted by the
clone functions maps to PMS event 23. The two registered UPnP
ContentDirectory update handlers are diagnostic-only stubs.
