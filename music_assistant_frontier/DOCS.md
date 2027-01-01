# Native Frontier – separate test app

**Version:** 2.10.16.37. **App:** Music Assistant Frontier (slug
`music_assistant_covela_frontier`). The earlier stable app is not upgraded.
Both server instances use the same host ports; stop all other Music Assistant
server apps before starting this one. Do not copy or restore the older app's
database over this fresh app just to enable the new player provider.

## Migration from covela-saticon

The new repository is `https://github.com/dacodano/musicassistant` and the
container image is `ghcr.io/dacodano/music-assistant-frontier`. This is a new
Home Assistant app repository identity, not an in-place update from the
old repository. Keep the existing app and its data; make a backup before
migration. Stop the old app before starting the new one because they use
the same ports. Do not remove the old app until the new instance is tested.

## Native sound profiles

Open the three-dot menu of a physical Frontier player and select its sound mode
(German UI: **Tonmodus auswählen**, in the physical player menu, not the queue menu). Profiles are read from that radio's
own FSAPI EQ preset list; names and availability can differ between models.
The selected profile is read from the receiver and changes are verified by
readback. This is hardware EQ, not MA audio processing. No virtual group-level
setting is provided; select each receiver directly even when grouped. The menu
appears when the receiver advertises multiple profiles after polling while on.
Grouped-client writes depend on the receiver firmware accepting the EQ command.

The temporary .36 DSP diagnostic logging is removed in .37. EQ list refresh
and active preset readback are unchanged. The Block C preset list, active
profile changes made via UNDOK, and publication to MA have been confirmed
on hardware. Per-model and grouped-client write acceptance remain separate
from this readback verification.

## Setup

1. Install and start this new app only after its published image has built.
2. In Music Assistant's player providers, enable **Frontier Silicon (Native)**.
   Enter the network remote PIN. Optional comma-separated IP addresses are
   provided for devices missing from SSDP. No addresses are baked into the app.
3. For this test, do not enable the separate DLNA provider for these devices.
   The Frontier provider internally uses the physical receiver's UPnP renderer
   for external MA content and native FSAPI for power, volume, mute, sources,
   playback state, grouping and device-reported metadata. The player name
   remains the receiver's name; the native group name does not replace it.
4. Confirm both standalone players can switch on/off, play a MA track, stop
   and select native sources. Use **Frontier: Ausgabeformat → Automatisch
   (nach Quelle)** on both players. Lossless music uses FLAC16/24 according to source depth when alone
   and LPCM16 by default when acting as a hardware group leader (including 24-bit source material). MP3 remains MP3;
   AAC is converted to MP3. Recognized FLAC radio stays lossless; unknown
   radio formats default to MP3. Flow mode off by default, Pause-as-stop on.
   A fixed FLAC selection uses the configured group PCM format; fixed WAV also
   enables the WAV relay standalone. The old AAC option is mapped to MP3.
   In the MA Frontier-only sync group settings, **Frontier: Gruppenformat**
   selects LPCM16 (default) or WAV16 (previous behavior). For native UNDOK-only
   groups the leader setting applies. Stop and start playback after changing it.
   LPCM live streams use chunked HTTP without a duration/Content-Length, WAV
   header or automatic renewal. The WAV fallback retains two-hour renewal.
   LPCM is experimental: short device tests passed, not yet integrated or long-term validation.
   At 44.1/48 kHz, known 16- and 24-bit source depths select the corresponding
   standalone FLAC output (including known FLAC radio). Unknown or other
   depths retain the former 24-bit fallback. Higher source rates remain
   limited to the supported 44.1/48 kHz rates by MA.
   A continuous FLAC flow uses the starting track's depth and retains that
   depth throughout the stream. Disable flow on a standalone player if
   per-track bit depth is required; leave the group flow setting unchanged.
   Stop playback before changing the format.
   To test native Pause/Play, disable **Pause durch Stopp ersetzen** on the
   physical output (the leader for a native group). The default remains on.
   MA's existing queue pause timeout is unchanged; live/group hardware
   acceptance still needs verification.
5. Under MA's built-in **Sync Group Player** create a saved group with just
   these Frontier players. Do not create a Universal Group. The native
   provider issues hardware create/add/remove/destroy commands via FSAPI,
   verifying the group identity/roles. MA sends only one stream to the
   group leader; Frontier AudioSync distributes it to the clients.
6. Start a known music track on the saved sync group. In the log, find
   `Frontier native audio:` and inspect server, attached clients and
   source_streamable. Listen to both devices, compare their displays and
   verify that they actually keep playing in sync. Stop the group, then play
   each device separately; replay the same saved MA group.
7. Test external device Spotify Connect, MA Spotify Connect, Tidal, radio,
   NFS, native inputs and a natural/skip title transition separately.

## Native WAV compatibility

A standard 44-byte PCM RIFF header, stereo 16-bit in native groups
and 24-bit for explicit standalone WAV, 44.1 or 48 kHz
(as known from the source; 44.1 kHz when unavailable), HTTP and DIDL
`audio/x-wav`, Content-Length and byte Range mirror the successful
hardware test. Only the physical leader can GET the URI; HEAD does not
claim a source. The relay uses one normal MA PCM streaming path, not a
second media provider request per retry. The unnecessary two-second forward
limit is removed. PCM is supplied on demand up to a depth-scaled unread-data budget (about 10.7 MiB for group WAV16,
16 MiB for WAV24), plus up to 60 seconds of replay history.
The only relay limit is memory/socket backpressure; MA's existing single-track
GAPLESS_BURST (60-second initial burst, then 1.1x) is used for non-realtime
Frontier WAV music tracks. Other codecs and upstream source pacing remain
unchanged. Live PCM is delivered immediately as data becomes available, without
an additional opening reserve. Existing MA, relay capacity/replay and native
hardware buffering remain unchanged.
There is a 25-second reconnect window; missing old Range or arbitrary forward
seek is refused. DEBUG log lines `Frontier WAV delivery` show queued PCM,
source read waits, consumer data waits and socket write waits.
Finite WAV length is calculated from available MA duration metadata,
not measured sample count; a short natural EOF of at most one second
is padded, substantial mismatches log a warning. Group live WAV16 declares two hours; standalone live WAV24 retains one hour.
For group live WAV only, the next transport URI is prepared within the last two
minutes of delivered PCM. A successful ordinary MA title enqueue always takes
priority over that optional renewal. The PCM source and bounded replay cache
remain shared across transport segments; the hardware may introduce a short
audible gap. Real integrated two-hour rollover and title handoff are still
under hardware test. Unknown-length chunked WAV failed the device test.
Known 24-bit PCM is reduced to 16-bit only for group WAV; this is not
bit-perfect for 24-bit source material. The observed receiver-side rate
near 2 Mbit/s is a hypothesis, not a measured firmware specification.
Run real device tests for local FLAC, Tidal, Spotify Connect, FLAC radio,
track changes and repeat switching between group and individual playback.

## Boundaries and rollback

Metadata is sent with the initial (or standard next) URI in simple DIDL-Lite
with track duration, performer, album and art where available. FSAPI metadata
is read from the receiver; the firmware does not expose a verified metadata-only
write. Spotify Connect uses the original continuous playback and standard MA source name on the receiver. The optional Spotify-specific receiver metadata snapshots and segmented-WAV title transitions have been removed for long-term listening tests. Metadata inside MA remains standard. No same-URI refresh,
forced ICY or early Spotify pre-cue. The standard MA Spotify Connect and
queue management are retained instead of porting previous custom overrides.
Native group source compatibility and audible synchrony remain hardware
acceptance criteria: a known non-streamable source is refused; no second
independent audio stream is started as a fallback. Group command payloads
follow documented FSAPI and the archived firmware handler inventory, but
create/destroy and external DLNA distribution still need live confirmation
on the VR-120 and Block-C.

Source and group metadata reflect actual hardware reads, not guessed values.
No clock/debug commands or firmware changes. The implementation is not an
UNDOK UI copy. For returning to the former app, stop MA Frontier, dissolve
a remaining native group in MA or UNDOK if necessary, and start the unchanged
old app. No data migration is performed.

## Spotify Connect metadata (.12)

No new settings. Initial title, artist, album and artwork are sent when available. Start Spotify Connect on a player or native group; enable DEBUG to inspect `Frontier Spotify initial metadata`. The current stream is not restarted to refresh the display. Hardware display acceptance, live track duration and subsequent title changes remain to be tested.

## Paused native Spotify and grouping (.13)

A verified paused standalone native Spotify source can join a native group without a redundant FSAPI Stop. Other source types, active playback and MA-owned playback retain the normal Stop behavior.

## Spotify Connect handoff (.16)

No new settings. Only the Stable .6 active-buffering, activation state query and deferred-start guard are restored, with handoff debug logging. Queue contents, native groups and receiver metadata remain unchanged.

## Optional physical power for native saved sync groups (.17)

For a saved static MA sync group with only Frontier devices, open that
group's player settings, then **Wiedergabegeräte-Steuerung →
Ein-/Ausschaltsteuerung**, and choose **Frontier: <group name> – Ein/Aus**.
Choose the control with the same group name, not a different group's control.
No settings are changed automatically. Mixed-provider and dynamic groups do
not receive controls. After a discovery/configuration change the control can
take a few seconds to appear.

The button switches the configured physical members, using their existing
FSAPI power commands. It does not force a native group to form when switching
on or start playback of individual radios. MA continues to manage grouping
on playback as before. Standby and MA's normal response to external power
changes may end an active playback session; this is not a new group algorithm.
When a member is off or unavailable, the group's displayed power is off;
status may take the next physical poll plus up to five seconds to settle.
If a group's power is already shown as off, MA can skip another off command
(as it does with other player controls). To switch off a remaining individual
radio in this mixed state use its own power button. Set the power control to
**Keine** or your previous setting to disable the feature. Test only one
group first with quiet volume: on, off, one device switched off independently,
then play individually and through the saved group. No settings are required
on devices themselves.

## Optimized standalone FLAC HTTP framing (.23; renamed in .31)

In the physical player's advanced settings, enable **Frontier: Optimierte FLAC-Wiedergabe
(Einzelgeräte)** for continuous FLAC with HTTP close framing without a declared length at startup
and chunked framing on the same URI after a confirmed native Pause/Play. Default
is off. Stop and start the source after saving. Only standalone FLAC live/flow
responses without an explicit length are affected; native groups, WAV/PCM,
MP3, finite tracks, buffering and audio processing are unchanged. Disable the
setting and reopen the stream to restore the previous behavior.

The original MA source and queue resume semantics are retained; actual resume
position and Spotify Connect handoffs need integrated hardware acceptance.

## Native Pause/Play status feedback (.24)

After a native MA-owned FSAPI Pause/Play command, the provider briefly reads
play.status and publishes only a confirmed change immediately. The normal
10-second polling interval and DMR position reads remain unchanged.

### Frontier: Netzwerkoptimierung (Multiroom)

Native Frontier sync groups and individual Frontier leaders expose **Aus (Standard – Audioqualität bevorzugen)**, **Ein (Netzwerk bevorzugen)** and **Geräteeinstellung beibehalten**. New/unconfigured groups default to off; explicitly saved choices are retained. MA applies the chosen group override to the actual native leader after stopped group setup and at the next stream start. The underlying device setting persists; preserve does not undo a previous override. The FSAPI value is checked before and after a write. Unsupported devices keep playing. The setting is independent of LPCM/WAV and HTTP framing. Firmware analysis indicates a possible ADPCM path with optimisation enabled; actual on-wire format has not been measured.
