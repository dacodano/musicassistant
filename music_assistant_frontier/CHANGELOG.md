# 2.10.16.37 – Stable native sound profiles

- Remove temporary .36 DSP diagnostic messages and their logging-only regression test. Keep all EQ functionality and polling behavior identical to .34/.36.
- Document the German MA menu label **Tonmodus auswählen**. Block C preset discovery, external EQ changes and MA state publication confirmed on hardware.
- No changes to playback, grouping, codecs, power, configuration keys or base image.

# 2.10.16.36 – Native DSP diagnostics

- Trace the existing EQ preset list read, active preset and MA's published sound-mode state at INFO level.
- No additional device requests, no changes to playback, grouping, preset selection or configuration.

# 2.10.16.34 – Native per-device sound profiles

- Expose the EQ presets advertised by each physical Frontier receiver through MA's existing sound mode menu; read back the active profile and confirm selections.
- No sound mode on virtual groups. The physical receiver is addressed directly, including while grouped; unsupported devices remain usable. No stream, codec, power, source or group changes.
- Hardware acceptance on individual models and grouped clients still needs verification.

# 2.10.16.33 – Network optimisation off by default

- Native Frontier groups and leader fallback now default to off. Explicitly saved options remain selectable. No change to audio codecs or group synchronisation.

# 2.10.16.32 – Frontier group network optimisation

- Added a native group setting: keep device setting (default), off, or on. Applies to the actual leader after stopped group setup and before stream start; verifies FSAPI readback. Unsupported units continue playback.
- No changes to codecs, HTTP framing, or group synchronization.

# 2.10.16.31 – Optimized standalone FLAC setting

- Rename the existing FLAC HTTP Close option to **Frontier: Optimierte FLAC-Wiedergabe (Einzelgeräte)** and clarify HTTP close on startup and chunked resume.
- Preserve the configuration key, default (off), existing per-player values and all playback behavior. No metadata, codec, group, buffering or transport changes.

# 2.10.16.30 – Experimental native group LPCM

- Add lossless group LPCM16 (44.1/48 kHz, stereo, big endian) with a lengthless chunked live relay. No WAV header, artificial live limit or URI rollover in LPCM mode.
- Group settings offer LPCM16 (default) or the existing WAV16 with two-hour renewal. No automatic fallback; select WAV and restart playback if required.
- Keep existing standalone FLAC/WAV and MP3/AAC routing, hardware grouping and synchronization. PCM relay preserves bounded memory, range requests for finite media and live reconnect handling.
- Direct hardware LPCM tests passed at both rates; integrated MA playback, pause/resume and long-duration stability require field validation.

# 2.10.16.29 – Experimental two-hour live group WAV renewal

- Restore the tested two-hour group WAV16 declaration.
- Prepare the next native transport URI only within the last 120 seconds of delivered PCM; keep a single upstream source and bounded existing relay buffers.
- Ordinary MA title enqueue always takes priority; it supersedes any future renewal URI. Keep MA queue identity and continuous elapsed time on transport-only renewal.
- A brief native STOPPED report at a confirmed delivered rollover boundary is tolerated for up to the existing reconnect window. No hardware sync, codec, finite WAV or standalone changes.
- Short accelerated HTTP and command-routing regressions are tested; real group/MA Tidal, Spotify and two-hour rollover acceptance remain pending.

# 2.10.16.28 – Four-hour group live WAV declaration

- Increase only the group live WAV16 declaration from two to four hours, following successful two-hour playback reported on .27.
- No automatic renewal, no changes to buffering, player/queue logic, standalone output, finite tracks or native hardware synchronization.
- Four-hour integrated playback remains to be verified.

# 2.10.16.27 – Restore .25 with two-hour group live WAV declaration

- Restore the complete .25 implementation, removing .26 automatic renewal and player/queue changes.
- Only group live WAV16 advertises two hours instead of one. No renewal or restart when the declared length is reached. Standalone WAV24, finite titles, playback controls, metadata, native grouping and buffering are unchanged.
- Hardware acceptance of longer WAV16 headers was confirmed at 48 kHz; two-hour playback still needs an integrated long-duration check.

# 2.10.16.25 – No extra live WAV opening reserve

- Deliver live WAV PCM immediately as data becomes available instead of waiting
  for three seconds of PCM (previously up to six seconds).
- Keep native hardware synchronization, groups, Pause/Play, finite WAV,
  relay capacity/replay/reconnect, codecs and upstream MA pacing unchanged.
- Direct native-group WAV16 synthetic-source test succeeded without the extra
  reserve; integrated Spotify/Tidal long-term acceptance is still pending.

# 2.10.16.24 – Immediate native Pause/Play status feedback

- After a successful MA-owned native FSAPI Pause/Play command, read the
  actual transport state with a bounded confirmation window and publish it.
- Re-anchor the existing elapsed-time clock on confirmed transitions; normal
  DMR polling remains authoritative for position and media identity.
- No changes to HTTP hybrid framing, source sessions, codecs, audio, group
  membership, or the regular 10-second polling interval.

# 2.10.16.23 – Experimental standalone FLAC hybrid resume

- Keep opt-in close framing for the initial live/flow FLAC GET. Before native
  FSAPI Play on the same URI, confirm that the standalone radio is paused and
  arm chunked framing for subsequent GETs. Reset the marker with the media.
- Keep existing MA queue and Spotify source/session handling, audio formats,
  pacing, buffers, groups, finite tracks, and default Pause-as-stop unchanged.
- Standalone VR-120 direct 48 kHz FLAC24 hybrid test resumed audibly after pause.
  Integrated MA resume position and source changes still need hardware tests.

# 2.10.16.22 – Experimental standalone FLAC HTTP close

- Opt-in per physical player: continuous FLAC uses HTTP connection-close
  framing without chunked encoding. Only confirmed standalone Frontier
  devices; explicit Content-Length, finite tracks, group WAV/PCM, MP3,
  audio pacing, buffering, metadata and source handoff stay unchanged.
- Raw VR-120 tests showed sub-second audible transitions with close framing
  for both FLAC16 and FLAC24; the integrated MA path needs hardware testing.
- Defaults off; disable the option to restore .21 behavior on the next stream.

# 2.10.16.21 – Native Pause/Play opt-in

- When Pause-as-stop is disabled, send MA-owned Pause/Play directly through
  FSAPI on standalone players and native group leaders. The Block may omit
  Play from UPnP CurrentTransportActions even though it accepts resume.
- Preserve the active URI, current/next media, stream and group membership.
  Reject client or unknown roles; leave native sources, Next/Previous, Stop,
  default Pause-as-stop and the MA queue timeout unchanged.
- Single-device FLAC24 with an open HTTP connection passed direct FSAPI and
  raw UPnP pause/resume tests. Group/live audio and the integrated MA path
  still require hardware acceptance.

# 2.10.16.20 – Publishing account migration

- Publish from `dacodano/musicassistant` to `ghcr.io/dacodano/music-assistant-frontier`.
- Build the identical Music Assistant 2.10.16 base and the confirmed .19 playback implementation for amd64 and arm64.
- No changes to playback, native grouping, audio formats, buffering, metadata, or Spotify handoff.
- The new Home Assistant repository identity requires a separate app installation; retain the old app and data until migration is verified.

# 2.10.16.19 – Source-depth standalone FLAC

- Standalone Frontier FLAC uses known 16- or 24-bit source depth at the existing
  44.1/48 kHz rates, independently of internal DSP precision. Unknown or other
  bit depths keep the previous 24-bit fallback. Applies to single tracks, live
  sources and the starting track of continuous FLAC flow; the stream format
  stays fixed until a new stream is opened.
- Advertise both 16- and 24-bit capabilities at both supported rates.
  Native group WAV16, explicit standalone WAV24, MP3/AAC routing, flow settings,
  relay, metadata, group power and Spotify handoff are unchanged.
- Hardware acceptance of standalone FLAC16 remains to be tested.

# 2.10.16.18 – Finite WAV end-of-stream sample alignment

- Retain incomplete PCM frames across arbitrary upstream HTTP reads and discard
  only a trailing incomplete frame at EOF (at most 3 bytes for stereo 16-bit,
  5 bytes for stereo 24-bit). Preserve all complete PCM frames within the
  declared length and the existing one-second rounding compensation.
- Log actual/declarative PCM byte counts, trailing fragments, exception reasons
  and final HTTP delivery status to distinguish source length discrepancies
  from early receiver closure. Larger shortfalls still fail visibly; no
  multi-second silence padding or forced track transitions.
- Hardware logs showed repeated early EOF and a ValueError at the end of a
  seeked Tidal track. Incomplete frame handling is reproduced in regression
  tests; whether this resolves the audible early transitions requires device
  testing. No change to live streams, native grouping, audio formats, source
  pacing, buffer sizes, metadata, SetNext or Spotify handoff.

# 2.10.16.17 – Optional physical power for saved Frontier groups

- Provider-only MA PlayerControl registration for saved static sync groups
  whose members are all physical players from this Frontier provider.
- Select the matching `Frontier: <group name> – Ein/Aus` once under the
  group's normal power control setting. No automatic configuration change.
- All members use their existing native FSAPI power command. The displayed
  group power is true only when every member is reachable and reported on.
  A partial failure is reported, not optimistically treated as successful.
- No forced grouping on power-on; standard MA session lifecycle on actual
  power changes remains in effect. The saved group is not removed.
- No changes to MA Core, sync group code, audio formats, relay, Spotify or
  metadata. Dynamic and mixed-provider groups are deliberately excluded.
- To disable, choose None (or restore the previous power control). Physical
  hardware acceptance, including source switching, remains to be tested.

# 2.10.16.16 – Restore Stable .6 Spotify Connect handoff

- Restore only the Spotify Connect handoff changes from Stable .6
  (f98e8e0185d69578c8e9ab1bf735ce047e2d6744): active buffering means playback
  intent, request Soloist playback state after session activation, reject deferred
  starts after deactivation, and restore handoff debug logs.
- No changes to native Frontier provider, group lifecycle, audio formats, relay,
  metadata, queue contents or gapless playback. No automatic queue clearing.
- The separate DLNA-specific pause-as-stop queue correction is not transplanted
  into Frontier hardware handling. Source switching requires hardware testing.

# 2.10.16.15 – Continuous Spotify Connect for long-term listening

- Remove both Spotify-specific receiver metadata experiments (.12 initial
  snapshot and .14 WAV segment switching), including the optional switch.
- Restore the original continuous PCM relay and ordinary DIDL handoff.
- Keep the .13 paused native Spotify group join fix, native multiroom,
  codec selection, finite-track SetNext and standard MA Spotify Connect.
- No changes to Tidal, radio, local playback, or standard MA metadata.
- Radio-to-Spotify takeover is a separate unresolved issue; not changed.

# 2.10.16.14 – Optional Spotify Connect metadata transitions (WAV)

- Default continuous audio is unchanged.
- Opt in on the physical group leader (or standalone WAV player) to send new DIDL
  via SetNext and rotate WAV segments on Spotify track URI changes.
- Native group WAV16 and explicit standalone WAV24 formats stay unchanged;
  one upstream PCM request spans all segments. No radio/Tidal/local changes.
- Known limitation: device recues/buffers at the boundary, audible gap possible;
  metadata timing is best effort, not sample-accurate. No duration required.
- The physical test confirmed changes to title/artist/album; cover rendering
  and integrated Spotify transitions remain hardware acceptance tests.

# 2.10.16.13 – Paused native Spotify group join

* User hardware log: group formation failed before MA Spotify playback, because an independently paused native Spotify source returned FS_FAIL to play.control=0. The affected Block reported sys.mode=1 (Spotify), play.status=3 (paused), group.state=0.
* Only the group preparation step now skips Stop when the device has no MA-owned media and fresh FSAPI readbacks confirm that the currently selected source ID is Spotify and playback is paused. Other stops still require the existing behavior; actual hardware group membership is still verified.
* All audio formats, buffering, Spotify metadata of .12, normal Stop, Tidal and local playback remain unchanged.

# 2.10.16.12 – Initial Spotify Connect metadata

* Read the current Spotify AudioSource session (or the fresh, active daemon metadata cache before stream claim) at the initial Frontier URI handoff. Include title, artist, album and artwork in the existing DIDL.
* Keep the live audioBroadcast class, resource URI, size and omitted resource duration unchanged. The native display's track duration and in-stream title updates are not solved by this change; no extra SetAVTransportURI, SetNext, pause or stop.
* No changes to Tidal, local tracks, radio, PCM/FLAC routing, WAV relay, native AudioSync or other applications.

# 2.10.16.11 – Native group WAV bandwidth compatibility

* Hardware logs from .10: 44.1 kHz/24-bit WAV delivery averaged about 2 Mbit/s despite 62.94 seconds of queued audio and zero waits for PCM. 48 kHz/24-bit WAV did not start and the group became idle; the exact hardware limit remains unproven.
* Native hardware groups use stereo PCM WAV 16-bit at 44.1/48 kHz (1.4112/1.536 Mbit/s). A 24-bit source is converted to 16-bit PCM by MA; this is a deliberate compatibility tradeoff, not bit-perfect output for those sources.
* Standalone FLAC24, standalone explicit WAV24, MP3/AAC routing, native AudioSync, DIDL and the .10 on-demand delivery remain unchanged. RIFF size, sample alignment, internal PCM format, live reserve and replay budget now use the actual bit depth.
* Regression checks cover both WAV depths and rates, exact HTTP Content-Length/byte ranges, scoped 16-bit conversion and unchanged 24-bit standalone output. Hardware playback validation remains pending.

# 2.10.16.10 – Frontier WAV on-demand delivery

* UNDOK reference measurement (working 44.1 kHz/16-bit WAV): 8 MiB received in 2.213 s, equivalent to 47.6 s of audio. The independent Ubuntu HTTP probe measured 30.3 Mbit/s, not the radio's internal buffer. UNDOK returned HTTP 200 even to Range requests.
* Remove the redundant two-second ahead limit in the WAV relay. Feed audio on demand, with a bounded 16 MiB unread-data budget plus a 60-second replay window; retain actual receiver/network backpressure. Recheck capacity after asynchronous reads so reconnects cannot overwrite unread samples.
* For finite non-realtime Frontier WAV music tracks only, select the core MA GAPLESS_BURST profile (60-second opening burst, then 1.1x). Keep standard MA source pacing, concurrency limits and live stream timing. Bank a three-second initial reserve for live WAV to tolerate jitter; startup may be delayed by up to six seconds when data is slow.
* Retain the proven 24-bit RIFF, fixed Content-Length, HTTP Range/reconnect, codec selection, media metadata and native AudioSync. Do not copy duplicate Content-Length headers or discard working Range support merely because UNDOK ignored Range on the independent test.
* Record WAV delivery metrics at DEBUG level every 15 seconds (queued PCM, source read, PCM wait and socket write maxima). Regression tests exercise the larger bounded buffer, reconnection, live startup reserve and verify the actual patched pacing condition is limited to the intended path.
* Physical playback and the long live/track duration limits of .9 still require device verification.

# 2.10.16.9 – Native group lossless WAV

* Direct hardware tests: canonical 24-bit stereo PCM WAV with exact HTTP length worked on both Block radios; an open/chunked WAV did not. A one-hour declared WAV played on both over a 35-second trial with a Range reconnection.
* Automatic output: lossless standalone FLAC24, lossless group WAV24, MP3/AAC as MP3. Known FLAC radio remains lossless. Unknown radio codec falls back to MP3; legacy AAC selector migrates to MP3.
* One renderer URI and one normal MA PCM source per WAV playback. Canonical PCM tag 1, 44.1/48 kHz, MIME audio/x-wav, fixed length, DIDL size, HEAD without source claim, and byte-exact bounded Range replay (60 seconds, 25-second disconnected grace).
* Finite length uses MA duration metadata; a discrepancy of up to one second on short EOF is padded, larger mismatch logged. Live WAV has a one-hour declaration; continuous multi-hour playback and MA-integrated audio quality must be verified on hardware.
* Native grouping, metadata on URI handoff, FSAPI controls and previous app remain isolated. No new firmware, parallel member streams or independent clock manipulation.
* Includes HTTP reconnect, source serialization, codec selection, PCM format, and RIFF regression checks.

# 2.10.16.8 – Frontier output diagnostic

* Visible single selector **Frontier: Ausgabeformat**: automatic, FLAC, MP3, AAC, WAV. Native group uses the leader's selection.
* Fixed selections override automatic format rewriting for MA-served music, radio and live sources; externally supplied URLs remain unchanged.
* Existing native group transport and 24-bit FLAC compatibility unchanged. MP3 group playback confirmed by user on .7; FLAC distribution requires further hardware testing.
* Regression tests cover the actual resolved URI and option values. No fallback to separate member streams.

# 2.10.16.7 – Frontier Native (experimental)

* Separate application from the Covela Stable / Meta Test app.
* New native physical player provider on the pinned original MA 2.10.16 base.
* FSAPI discovery, power, volume, mute, source selection, display metadata,
  native group formation and verified member changes.
* Built-in Sync Group Player integration, hardware AudioSync, one MA stream.
* UNDOK-style simple DIDL transport metadata, per-source codec selection,
  provider-only FLAC 24-bit compatibility.
* No inheritance of the previous Universal Group, Spotify pre-cue, global
  stream-controller, queue or same-URI metadata experiments.
* Requires physical device acceptance testing.
