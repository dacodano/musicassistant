# Spotify Connect: native Lossless-Fähigkeit (16.12.2026)

Statische Analyse des unveränderten Original-Firmwarekerns des Block VR-120.
Alle Adressen sind gemappte META-Adressen, nicht Dateioffsets.

## 1. Integrierter Spotify-Client

Der Versionsstring an 0xb0e6ee30 lautet HEAD-v3.103.26-g83b3d450.
Der Wrapper SpPlaybackSetBitrate bei 0xb0511328 ruft 0xb0515a6c auf.
Dort wird bei 0xb0515aac der angeforderte Enum-Wert mit 3 verglichen;
größere Werte liefern Fehler 1 (0xb0515c04), 0 wird auf 3 abgebildet.
Die SDK-Initialisierung prüft max_bitrate separat (0xb0517714 ff.) und
liefert bei ungültigem Wert 5. Die Zuordnung der drei Qualitätsstufen
zu 96, 160 und 320 kbit/s ist bei 0xb0508b60..0xb0508b84 vorhanden.
Der Auswahlpfad 0xb05088e8 ff. sucht abhängig von der Qualitätsstufe
bevorzugt die Format-IDs 0, 1, 2.

Bei 0xb050897c..0xb0508a5c liegt eine Sprungtabelle für die IDs 0–9,
die das nominale Bitratenfeld füllt. Größere IDs erhalten dort 0.
Die Werte lauten 96,160,320,256,320,160,96,0,24,48 kbit/s.
Der öffentliche, reverse-engineerte Librespot-Protobuf-Enum ordnet
diesen IDs Ogg Vorbis, MP3 und AAC zu; modernes FLAC steht dort unter
16 bzw. 22 (24 Bit). Das ist eine plausible Übereinstimmung der
Formattaxonomie, **kein** Nachweis sämtlicher Decoder- oder Serverfähigkeiten.
Die Tabelle alleine schließt andere, nicht erkannte Decoderpfade nicht aus.
Ein interner Vorbis-Decoder ist hingegen durch die Fehlermeldung
und deren Referenz bei 0xb0527b18 positiv nachgewiesen.
Ein bedingter Guard bei 0xb0520c90..0xb0520cf0 erwartet Stereo und
44.100 Hz; er ist nicht als allgemeines Sample-Rate-Limit zu interpretieren.

## 2. PCM-Übergabe: ermittelte Schnittstelle

Die ursprüngliche Integration registriert den Audio-Callback
0xb04fff20 als zweiten Eintrag (Offset +4) von fünf Callback-Pointern
(0xb04fecf4..0xb04fed38). Der Aufruf geht über 0xb0511bfc,
0xb051596c und 0xb05062bc. Letztere Funktion prüft insbesondere
on_notify und on_audio_data und kopiert die Struktur nach 0xb0e7cc30.
Bei 0xb0520ecc wird eine Byte-Anzahl durch vier dividiert; der
Decoder-Ausgabepfad ruft bei 0xb0520f00 den Dispatcher 0xb0505a78.
Dieser lädt den registrierten Audio-Callback aus Offset +4 und
ruft ihn indirekt bei 0xb0505ac8 auf.

In der Anwendungsfunktion 0xb04fff20:
- Stereo: Kanalzahl bei 0xb0500104..0xb0500110 geprüft; Kapazität durch
  vier geteilt und zu kopierende Sample-Anzahl mit vier multipliziert
  (0xb0500124, 0xb050012c). Kopie bei 0xb0500138, Länge bei Paketoffset
  +36 (0xb050013c). Vier Byte pro skalarem Sample, acht pro Stereo-Frame.
- Mono: Kapazität durch acht geteilt; ein 32-Bit-Wert wird in beide
  Stereokanäle kopiert (0xb050014c..0xb0500180).
- Pakettyp 0x14 (dezimal 20) in Byte +38 (0xb050018c..0xb0500190).
  Zwei unabhängige FSB-Namenstabellen, 0xb0689a70 und 0xb012f9e0,
  bestätigen an Index 20 FSB_TYPE_DATA_PCM. Index 0 ist INVALID,
  19 MP3, 35 FLAC. Die ersten 36 Namen stimmen bytegenau überein.
- Abtastrate wird aus Format-Offset +4 in den PCM-Header kopiert
  (0xb05001b8..0xb05001bc); Übergabe an gemeinsame Queue über
  0xb05001f4 -> 0xb04fccb0 -> 0xb04ce8e4 -> 0x80020f44.

Zum Vergleich: der eigenständige FLAC-Ausgabe-Callback 0xb0108798
verschiebt seine PCM-Werte mit 32 minus Bittiefe (0xb01087cc ff.),
schreibt zwei 32-Bit-Werte pro Stereo-Frame (0xb0108850, 0xb0108868),
speichert Framezahl mal acht als Nutzdatenlänge (0xb01088ac/b0).
Der I2S-Empfangspfad prüft Pakettyp 0x14 (0xb0100db4/0xb0100dd0).
Das ergibt ein konsistentes Paketlayout. Die vollständige Queue-Route,
numerische Ausrichtung und tatsächliche Nutzbitbreite der Spotify-Samples
sowie mögliche Resampling-/DSP-Schritte bleiben zu verifizieren.

## 3. Offizielle SDK-Historie und Konsequenz

Spotify dokumentiert in seinem eSDK-Changelog:
- 3.166.69: letzte SDK-Version mit direkter PCM-Audioübergabe.
- 3.167.55: Umstieg aller Konfigurationen auf Media Delivery.
- 3.204.105: Anfrage und Empfang von 24-Bit-FLAC und Anpassung der
  Referenzdecoder/-treiber für 24-Bit-PCM.

Das alte eingebettete SDK arbeitet mit der früheren PCM-Callback-API.
Eine moderne offizielle Integration wäre deshalb kein bloßer Austausch
der Versionsnummer oder des Bitraten-Enums. Sie müsste auch den
Media-Delivery-Empfang mit einem passenden Decoder und dessen
PCM-Ausgabe verbinden. Ob eine aktuelle passende META/MeOS-Version
des SDK erhältlich ist, ist nicht nachgewiesen. Spotify-Unterstützung
bzw. Zertifizierung des Produkts wären separat zu klären. Der
vorhandene interne FLAC-Decoder ist ein interessanter
Integrationskandidat, kein Nachweis einer direkt kompatiblen ABI.
Die 24-Bit-/44,1-kHz-Zielrate liegt innerhalb der in der
FLAC-Ausgabefunktion gefundenen Grenze von 48 kHz; eine hardwareseitige
Änderung ist anhand dieser Daten nicht offensichtlich erforderlich.
Bitgenaue Wiedergabe bis zum DAC ist daraus nicht ableitbar.

## 4. Offene Schritte

- FSB-Queue und Buffer-Konvertierungen bis I2S verfolgen; prüfen, ob
  24 Nutzbits und 44,1 kHz erhalten bleiben oder auf 48 kHz umgerechnet werden.
- Speicherbudget, Plattform-ABI und Schnittstellen eines gültig verfügbaren
  neueren SDK prüfen; Hersteller-/Zertifizierungsanforderungen separat.
- Wiederherstellung und Signatur erst klären, bevor überhaupt ein Test
  modifizierter Firmware erwogen wird. Keine Firmware geändert oder geflasht,
  keine Spotify-Verbindung, Zugangsdaten oder Inhalte angefordert.

## 5. Reproduktion

```sh
sha256sum -c SHA256SUMS
python scripts/decode_spotify_formats.py analysis-output/mapped analysis-output/core.bin > /tmp/spotify-formats.json
cmp /tmp/spotify-formats.json analysis/spotify-formats.json
```

Der Prüfer validiert Originalkern-Hash, ausgewählte Instruktionsworte,
SDK-Strings, die Bitraten-Sprungtabelle sowie beide FSB-Namenstabellen.
Die mitgelieferten Disassembly-Auszüge dienen der manuellen Kontrolle;
die JSON-Ausgabe ist keine dynamische Ausführung oder Emulatorprobe.

Quellen:
- https://developer.spotify.com/partner/documentation/commercial-hardware/implementation/changelog
- https://docs.rs/librespot-protocol/latest/librespot_protocol/metadata/audio_file/enum.Format.html
- [Abtastratengrenzen](sample-rate-limits.md)
- [Audio-Taktbaum](audio-clock-tree.md)
