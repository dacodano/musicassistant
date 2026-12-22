# DMR DPQ mutation and externally supplied metadata
16 December 2026 – follow-up to content-browser-metadata.md.

## Result
No independent current-track metadata setter was found in the direct
DLNA playback queue's dispatcher. The current-URI SOAP action goes
through normal connection setup, and the next-URI SOAP action
constructs an item to add to that queue, not an update to its active
item. This is stronger negative evidence than the mere absence of an
action name in the firmware string inventory. It is not proof of
absence across every optional service or runtime configuration.

### 1. SetNextAVTransportURI end-to-end
SOAP literal b0b24220 matched at b04d144c, then call b04d0250 at
b04d146c. The upper DMR SetNextAVTransportUri routine b04de85c logs
the action at b04de8b0 and constructs message type 16 at b04de8e8.
Upper dispatch slot b0b31d08[16] = b04df478. On the success path
b04df5d4–b04df5f4 updates next-related state and calls b04e1dc8.
That produces lower command type 17 at b04e1dd0. Lower dispatch
table b0b3347c[17] = b04e2218. It frees prior next string storage,
copies the new URI/metadata, and constructs internal command pair
0x00820801/0x00820901 (b04e22f8–b04e2308), then tail-branches to
b049ac44 at b04e2320. Original log label at b0b334cc is
dmrCtCmdDpqListAddItem; this is the same add pair as the initial
item path b04e20bc–d0 (log "Add item" b0b3208c).

Queue command flow via b049ac44 -> b047f3a0 -> b0477010 is established
in the preceding audit. The latter wraps data and command pair as an
asynchronous type-10 internal message. The DMR-private provider table
contains a pointer at b0b28148 to b04dafb0. That function dispatches
an index 0..4 via jump table b04db024..34. In the relevant branches:

| index | code compared/constructed | entry | evidence |
|---|---|---|---|
| 0 | 0x00820900 | b04db038 | fetch/clone indexed item through existing interface; no direct current URI DIDL setter |
| 1 | 0x00820901 | b04db4b0 | direct URI/item add |
| 2 | 0x00820902 | b04db76c | range/index removal and list management |
| 3 | constructs 0x00820903 | b04db864 | 4-byte result/request via b0478098; no DIDL pair copied here |
| 4 | 0x00820902 | b04db894 | alternate indexed removal handling |

The exact semantics of 0, 3 and 4 are inferred from the operations,
not recovered function names. The index-1 and remove paths are
corroborated by original DMR caller logs. The dispatch table and
pointer slot are directly present; not all intervening indirect calls
from type 10 to this provider are decoded.

### 2. Direct URI insertion, not current-item mutation
Index-1 branch compares command 0x00820901 at b04db4b0–b04db4bc.
It constructs a URI descriptor beginning with original "dmruri://"
b0b28060 at b04db4d4, concatenates the passed URI at b04db4e4, then
when the second string exists, adds a space b0b2806c and that string
at b04db500–b04db510. This is an internal representation, NOT an
external network protocol or URI to send to the Block.
It reads a count at b04db518 and compares against a bound at
b04db524–28; the accepted branch allocates new structures
(b04db5a8, b04db5b8, b04db5d0, b04db5f4), links them
(b04db60c), and queues an item via b04db6f4. No comparison of
the supplied URI against the currently playing URI or overwrite of
the current playlist metadata is present in this accepted branch.
The indexed removal caller b04e2118 logs "Remove items %d to %d"
(b0b3209c) and uses command 0x00820802/0x00820902.
b04e2324 logs dmrCtPmsListRemoveByIndex and also uses that pair.

Therefore supplying the same URI as next URI with a different DIDL
document does not establish a current-track metadata replacement.
It stages/manipulates a queue item. Repeated calls may be rejected,
replace a staged entry via queue logic, or trigger re-cue; runtime
result and audible continuity are untested. Do not retry them
aggressively or rely on SOAP success as a metadata-change confirmation.

### 3. Other possible routes
- The registered IAM metadata slot is represented by b0b2815c ->
  b04da23c. It asks b047d728 for underlying interface state, checks
  for a non-null indirect callback and forwards there rather than
  explicitly rewriting the current DPQ item's metadata. This is an
  indirect candidate route only if a suitable underlying interface is
  installed; no external API for it has been established.
- The current property getter b047e868 selects context+116/+120 and
  reads separate property arrays. Merely changing the next item or
  firing a UI notification cannot guarantee current values change.
- Complete mapped-string scan for OpenHome, playlist service, SetTrack,
  SetMetadata, UpdateObject etc. found no corresponding external
  action names (only the known SetAVTransportURI/SetNext and unrelated
  strings). This is supporting negative evidence, not a complete
  runtime service inventory.
- Current URI successful path b04e153c -> b04e1e10 -> lower connect,
  b04e2948 -> pmsDisconnectAll is confirmed again; no identity
  short-circuit in the examined success path.

### 4. MA consequence
Do not add an alleged metadata-only FSAPI or UPnP command to DEV.
No verified current-title-only command is available in the analyzed
firmware. Existing experimental SetNext pre-cue is a transition
mechanism, not a workaround for changing metadata inside one HTTP
stream. Original firmware and both MA branches left unchanged.
The static result narrows the uncertainty to unknown runtime services,
external modes beyond direct DMR, and indirect callbacks with no
verified network entry. A real device test is still required;
the prior device IP 192.0.2.31 was unreachable from the cloud
analysis environment (HTTP connect failed).

### 5. Reproduction and practical live test
- python scripts/inspect_dmr_queue.py: checks exact original words,
  command pairs, lower/upper dispatch slots and branches.
- analysis/dmr-queue-word-excerpts.txt: full raw excerpts including
  the DPQ command handler. Decoder remains limited to relative branches,
  known archived instruction annotations and exact word checks.
- scripts/probe_dmr_live.py: dependency-free LAN-side inventory of
  all advertised UPnP services/SCPD actions with optional read-only
  polling of AVTransport and FSAPI metadata. No stream changes.
  On the same LAN as the radio, while playing via Music Assistant:
  `python3 probe_dmr_live.py 192.0.2.31 --seconds 60 --fsapi --ask-pin > vr120-live.jsonl`
  Skip --fsapi/--ask-pin initially if PIN unknown. Review/redact
  private media URLs or tokens before sharing the file. If SSDP
  fails, provide the actual descriptor URL with --description.
- python scripts/test_probe_dmr_live.py: offline tests for descriptor
  parsing, read-only action allowlist and URL restriction.
  These do not simulate the Block's actual firmware.
