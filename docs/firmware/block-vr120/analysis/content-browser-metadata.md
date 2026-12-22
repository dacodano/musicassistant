# Content Browser, ContentDirectory notifications and current-track refresh
16 December 2026 – follow-up to external-metadata-audit.md.

Original archived firmware FS2026-0500-0792.2.14.24.EX81323-1A9.
Static analysis of mapped bytes, not on-device execution. Decoder remains
limited; direct branch targets and exact instruction words checked against
the archived code. No firmware changes, no MA DEV or Stable changes.

## 1. Important correction: two separate event number domains
The previous audit's b0480654 (CB playlist output 23) is NOT PMS event 23.
The newly identified translator at b049a434 distinguishes them.

- cbPlConnect is identified by its original log at b0aecbd4 and
  ControlRegister() set token to %d at b0aecac4. At b048091c / b048092c,
  a MOVT/ADD pair builds address b0480360 (callbackFromCbToCbPl, log
  reference b04803c0); that pointer is passed to b04777bc at b0480930.
  A second pair b047fea4 / b047feac passes the same pointer to b0477708
  at b047feb0 (teardown path with null companion argument).
- The DMR's existing registration calls PMS b049b718 at b04e2a3c.
  Inside that routine b049b95c / b049b97c builds pointer b049a434 in
  D1Ar5, passed to cbPlConnect b04807f0 at b049b984. Thus the relevant
  CB playlist callback translator is configured in the PMS connect
  path used by DMR, not merely a separate UI browser module.
- b047e53c forwards CB playlist events via the context callback:
  b047e588 loads slot +4; null check at b047e58c; b047e594 and
  b047e5a0–b047e5c4 prepare and tail-dispatch indirectly. Full
  indirect runtime dispatch and exact context layout are not claimed.
- b049a434 allocates its queued message via b049a148, sets message
  task +16 to 8 at b049a48c–90, and translates the incoming event
  number in D0.5. Compare 23 at b049a4d0, EQ at b049a4d4, produces
  24 at b049a500 (PMS_EVT_CONNECT_COMPLETE). Compare 26, then 27 at
  b049a4f4, EQ fallthrough at b049a4fc, produces 23 at b049a544
  (PMS_EVT_TRACK_INFO_UPDATED). Both branch to the common payload
  store b049a560 and queue call b049a570 -> b049a1c0.
  Task table slot 8 -> b049c7cc; other than special item-add/delete
  events, the event is passed at b049caa4 to b0499eb8.
  The subsequent DMR event-23 bridge was verified previously.

| CB playlist event | PMS event | Meaning in PMS |
|---:|---:|---|
| 23 | 24 | CONNECT_COMPLETE |
| 27 | 23 | TRACK_INFO_UPDATED |

The prior report's candidate b0480654 emits CB event 23 after the
content-readiness logic. It is not the independent track-info event.

## 2. Actual event-27 producers found
Direct calls to b047e53c with constant D0Ar2=27:
- b047ecbc -> b047ecc4, function with original log label
  cbPlClonePrevNextEntry (string b0aecbbc at b047ec84).
- b047f058 -> b047f060, function with original log label
  cbPlCloneEntry (string b0aecafc at b047f020).

Both have original log reference "freeing newItemStruct" b0aec720,
and conditional paths leading to the event emission. This ties
PMS TRACK_INFO_UPDATED to playlist item cloning / replacement, rather
than simply receipt of arbitrary external metadata bytes.
The exact predicate controlling clone-triggered event 27, and whether
a media service can refresh the *current* item asynchronously without
changing the transport, remain open. No externally callable clone
operation has been identified.

## 3. ContentDirectory event ingress exists, but its handlers are stubs
The firmware recognizes two actual incoming XML property names, not
just unused strings. In the property traversal at b04b2710–2854:

| Property | Literal | Compare | Parse | Callback slot / indirect call |
|---|---|---|---|---|
| ContainerUpdateIDs | b0b21fdc | b04b2760–64 | b04b2778 | b0b22968 / b04b27ac |
| SystemUpdateID | b0b21ff0 | b04b27cc–d0 | b04b27e4, b04b27f4 | b0b2296c / b04b2828 |

The pointer slots are populated in b04d69ac–a0c:
- b04d69d4 + b04d69dc construct b04d6c28; b04d69e0 + b04d69e4
  address and store into b0b22968.
- b04d69ec + b04d69f4 construct b04d6b9c; b04d69f8 + b04d69fc
  address and store into b0b2296c.

The entire two registered functions were examined, not merely the
string references:
- b04d6c28–b04d6cb0 logs original literal b0b277b8:
  "MSCP Event from %s/ContentDirectory/ContainerUpdateIDs: %s"
- b04d6b9c–b04d6c24 logs original literal b0b2774c:
  "MSCP Event from %s/ContentDirectory/SystemUpdateID: %u"
- BOTH reference the original message b0b27788:
  "Action is not supported by this implementation."
  at b04d6c90 and b04d6c04 respectively. They call/tail-branch to
  the diagnostic logger b04ceb0c or return. Neither contains a
  direct or indirect invocation of a playlist refresh or metadata update.

Thus this registered MSCP handler pair cannot cause a refresh of the
current DMR title simply by a remote media server changing its
ContentDirectory IDs. No observed handler replaces the current item's
DIDL; the message also does not include that DIDL. Runtime replacement
of these callback pointers or a separate subscription route was not
exhaustively excluded. There is no positive evidence for such a path.
The earlier audit's candidate is now narrowed: item-copy event 27
does reach the PMS metadata numbering domain, but these external
UPnP notification hooks do not invoke it.

## 4. Consequences for MA experimental gapless source
Nothing here justifies implementing a fake ContentDirectory server
solely to send SystemUpdateID/ContainerUpdateIDs/NOTIFY to the Block.
Likewise, an external controller cannot call the internal CB playlist
event directly via any API established so far. The previously audited
SetNextAVTransportURI opt-in pre-cue remains the non-disruptive
candidate for *track transitions*, not unrelated current-title refresh.
No firmware or application code is modified in this investigation.

Next: if independent refresh is still sought, examine the DMR-private
content provider's implemented item mutation methods and their
external bindings (not generic ContentDirectory update events).
The physical device's SCPD inventory and traffic capture remain useful
for ruling in/out unrecognized runtime-specific actions.

## Reproducibility
Run `python scripts/inspect_content_browser.py` from the repo root.
Checks the literal addresses, exact instruction words, relative calls,
callback registration pairs, CB/PMS event translation and task table.
Detailed raw evidence in content-browser-word-excerpts.txt. Original
hash checked with `sha256sum -c SHA256SUMS`. This is not a full
indirect-call graph or a test of a live device.
