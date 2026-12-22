# DLNA track transitions and pre-cue – 16.12.2026

Static analysis only, original VR-120 build, continuation of metadata-transport.md.
No device access, no software changes. Names in backticks are recovered
original string references where indicated. Addresses are META app addresses.

## 1. Next URI is a staged command, not the current metadata

b04e2268–b04e2320 copies URI and metadata and dispatches through
b049ac44 -> b047f3a0 -> b0477010. At b0477044 a 12-byte command payload
is allocated; b0477058–60 stores the two command codes and data pointer.
b0477068 calls b0478000 with command type 10. Consequently the action
is asynchronous at the internal controller boundary; SOAP success alone
cannot certify that the next stream is already fetching or playing.

## 2. Playback state machine and cue path

Original PMS state names include INVALID, STOPPED, EXPECTING_RSF_START,
EXPECTING_SB_END, EXPECTING_RSF_END and FAILED. In processExpectedSbEvent
b049a58c the event translation is visible:

| Source event (named by log literal) | PMS task message | Handler |
|---|---:|---|
| SB_EVT_SB_END (12) | 9 | b049c5e4 |
| SB_EVT_RSF_END (14) | 10 | b049c538 |
| SB_EVT_RSF_START (13) | 11 | b049c148 |
| PMS_SB_EVT_RSF_NEW_METADATA (19) | 14 | b049bd4c |

The task dispatch is b049d570–a0, table b0b11cc0, 1-based messages.
The message's original event code is kept at +24, task code at +16.
This also closes an earlier gap between incoming stream metadata and the
PMS handler (lower event source dispatch 0x35/0x202 still not fully mapped).

On RSF_START when state=2 (b049c168–70), b049c184–88 clears fields
and b049c18c calls b049c008, which branches to pmsNextAndCue b049bf14.
At b049c1b4–bc it also emits PMS_EVT_TRACK_STARTED (1).
pmsNextAndCue uses b047fb38 or b047f9f0, then calls pmsCueTrack
(b049bfc8 -> b049be38) conditionally. pmsCueTrack calls b047fd28 and
b04847a4; latter constructs a per-stream context and invokes a table
of candidate handlers. The original log strings are at b0b11d24 and
b0b11d34, plus Cueing track b0b1184c.
This proves an active cue path can run already on start of a track.
It does NOT prove that HTTP GET for the next URI occurs before the
old stream finishes, or that audible samples are preloaded.

Further, task type 8 at b049c7cc handles payload event 21 or 22,
matching PMS_EVT_LIST_ITEM_ADDED/REMOVED numbering. In state 3/4,
it checks list/flag conditions b047e3a0 and b047e3e0, logs
"hit buffer" / "would hit buffer", and invokes pmsNextAndCue at
b049c85c or b049c924. This supports a re-cue route when list contents
change during playback; precise origin of each 21/22 task payload and
actual HTTP open timing still needs validation.

SB_END handler b049c5e4 calls b047fc50 and changes state 3 -> 4
(b049c660–68 or b049c6b4–bc) conditionally. RSF_END handler b049c538
in state 4 invokes b049c3c4 (pmsHandleSbRsfEndCommon). Multiple
branches depend on flags/current-next indices, including a list-end
reset (original log at b0b118bc). This means there are distinct
internal start/end transitions, not simply one HTTP close event.
Exact association with audible PCM output timing remains unproven.

## 3. Complete DMR UI event bridge

PMS registration at b04e2a2c–3c passes pointer b04e2a94
(dmrCtPmsCallback) to b049b718. PMS event generator b0499eb8
calls registered pointer in context +0x688c. Event 23 is mapped to
DMR queue type 11, then b04e16e4 checks state !=5 and sends controller
callback 4. The callback address is registered b04dda94–9c:
b04dd8c4 via b04e1ee0, stored at context+4864 b04e1f1c.
b04dd8c4 constructs a message of type 23, writes callback code
at message+24 (b04dd8d8). The upper DMR task b04e0c64 dispatches
via table b0b31d08 (GP+0x4a7990), index 23 -> b04de080.
Its switch b04de090–c4 uses callback code 4 -> b04de220,
sets DMR_EM_MEDIA_INFO = 5, invokes b04ddfc4 at b04de228.
The registered app bridge b041baa4 adds 0xf00, so UI handles 0xf05.
The TRACK_STARTED path produces MEDIA_PLAYING and re-reads current
track properties. These update the DMR-private title and shared FSAPI
fields as previously documented. TRACK_INFO_UPDATED=23 and upper
message type=23 are separate numbering domains. Runtime event
ordering vs audio output still open.

## 4. musicTrack vs audioBroadcast: class bits now decoded

Class table at b0b27da8, index 8 = audioItem, class subtype table
at b0b27e70, index 7 = audioBroadcast, index 8 = musicTrack. Lookup
b04d7a8c starts index at zero and returns matching index.
Parser b04d80c0–b04d810c shifts intermediate class index by 10;
b04d812c–b04d814c shifts subtype index by 6 into object+20.
Thus shared audioItem bits 0x2000, subtype bits 0x1c0 vs 0x200.
Artist parser b04d9128–34 checks class & 0x3c00 == 0x2000,
album parser b04d902c–38 same; BOTH classes satisfy this predicate.
Album also has a separate container subtype test. Consequently
audioBroadcast alone does not make artist/album impossible in this
parser. Actual downstream property conversion/UI may still differ.
No evidence to mislabel a continuous radio station as musicTrack merely
to enable these fields. Actual finite song segments should use musicTrack.

## 5. HTTP EOF and experimental MA branch

HTTP reader logs explicit end-of-stream (connection closed) at b048d90c
and b048dad8. In these branches it clears counters at +40 and
returns status 6; separate status 7 error paths exist. This suggests
connection close CAN be accepted as end-of-stream; do not conclude
all premature closures or Content-Length mismatches are accepted.
No live traffic observed.

Read-only source comparison, covela-dev-gapless-source,
music_assistant/providers/dlna/gapless_source.py, blob
a0645a0308b24f37bf110af64a35f80ecc79b2f2:
- L409–445 sends SetNextAVTransportURI only when current URL and session
  match.
- L481–529 checks metadata every 250ms. Only after a changed identity
  is seen AND SOAP completes successfully does it start next encoder
  and finish current PCM segment at a whole frame boundary.
- L679–687 waits optionally for next encoder ready then sends EOF.
- L607–615 forced_content_length advertises 12 hours, closes socket
  at actual segment EOF; chunked profile enables chunked framing.
- L628–633 rejects a second GET for a segment with 409.

The experiment reacts to new metadata rather than knowing the actual
sample at which Spotify transitions. If metadata timing or SOAP
latency differs from the PCM boundary, new audio may arrive while
old encoder/metadata remain in use. This is a plausible cause of
late metadata; not proof of audible interruption. Actual exact PCM
boundary, next GET timing, HTTP framing, decoder startup and buffering
are separate uncertainties. The finite track with correctly measured
length is the positive control for EOF; test chunked separately;
forced length introduces a length mismatch, so test separately only
if needed for device compatibility. No reason to alter stable playback.

## 6. Next controlled test

Two known finite tracks, same rate/bitdepth (48 kHz/24 bit or 44.1/24),
no ICY, separate URL and full DIDL. Log SetNext response, first GET/HEAD
next track, first byte/last byte of both, CurrentTrackURI changes,
FSAPI name/artist/album, and audible transition. Stage next early,
not only once current track's metadata changes. Compare accurate
Content-Length vs valid chunked termination; continuous FLAC is a
negative control. Use distinct marker tones or sample-level capture
to identify audible gaps and metadata offset. Then assess whether
the live Spotify backend can provide reliable future track timing or
whether a delayed PCM window is needed. No runtime conclusions without
measurements.
