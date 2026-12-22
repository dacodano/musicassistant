# Block VR-120 – Forschungsarchiv für Music Assistant

Stand der ursprünglichen Analyse: 15.–16.12.2026. Übernommen am 22.12.2026.
Dieses Verzeichnis dokumentiert die Ergebnisse aus dem separaten Firmwareprojekt; es ist **kein Bestandteil des Music-Assistant-Laufzeitcodes**.

- Originalprojekt-Commit: `fdaa3cd6c5e22c2f16c7ed4f62c88221af2a7cd0` (Archiv-HEAD).
- Quellarchiv: `block-vr120-firmware.zip`, Revision 17, SHA-256 `2455d61a73af5ef775efd98cf26911d26a7ee8420f65f855e142a4d2bf325d9e`.
- Enthalten: sämtliche Markdown-Forschungsberichte, strukturierte Analyseergebnisse und eigene Analysewerkzeuge.
- Nicht enthalten: Originalfirmware, extrahierte Kern-/Speicherabbilder, Hersteller-Webressourcen, umfangreiche Disassembly-/Instruktionswort-Dumps und generierte Audiodateien. Diese sind weiterhin im vollständigen privaten Quellarchiv vorhanden. Verweise darauf in historischen Berichten beziehen sich auf das Quellarchiv, nicht auf vorhandene Dateien dieses Git-Verzeichnisses. Die Offline-Werkzeuge benötigen teilweise diese Originaldaten sowie zusätzliche Analyseabhängigkeiten.
- Lokale IP-Adressen wurden durch Dokumentationsadressen (192.0.2.0/24) ersetzt; für LAN-Tests die tatsächliche IP verwenden. Keine Zugangsdaten oder privaten Testlogs enthalten.
- Historische Vergleiche zu MA-Branches gelten für die jeweils genannten Blobs, nicht automatisch für den heutigen Stand unter dacodano.
- [Aktuelle Einordnung für Music Assistant und beobachtete Gerätetests](integration-notes.md).

---

## Ursprüngliche Projektbeschreibung

Separates Git-Projekt für die **Offline-Analyse** der Original-Firmware des Audioblock Block VR-120. Kein Flashen, keine Änderung an den Music-Assistant-Repositories.

## Erfasste Firmware

| Eigenschaft | Wert |
|---|---|
| Hersteller | Audioblock / Frontier Silicon Ltd |
| Gerätekennung | ir-mmi-FS2026-0500-0792 |
| Installierte Version laut UPnP-Gerätebeschreibung (15.12.2026) | V2.14.24.EX81323-1A9 |
| Verschlüsselung, Signatur | Kern entpackbar; MD5 und CRC geprüft, kryptografische Signatur offen |
| Format laut `file` | Frontier Silicon firmware download, MeOS version 1 (ISU-Formatkennzeichen, keine bestätigte OS-Release-Version) |
| Originalgröße | 2.995.083 Bytes |
| Ablage | `firmware/original/ir-mmi-FS2026-0500-0792.2.14.24.EX81323-1A9.isu.bin` |

Die Download-Datei entspricht nach Kennung und Versionsstring im Binärheader der Gerätebeschreibung. Sie ist ein Hersteller-Updatepaket und **kein vollständiger Auszug des gerätespezifischen Flash-Speichers**. Eine Hersteller-Signatur wurde noch nicht geprüft.

## Herkunft und Verifikation

- Quelle: [Frontier Silicon Originaldownload (HTTPS)](https://update.wifiradiofrontier.com/Update.aspx?f=/updates/ir-mmi-FS2026-0500-0792.2.14.24.EX81323-1A9.isu.bin)
- Abruf: 15.12.2026, HTTP 200, application/octet-stream.
- Zweiter Abruf über HTTP: identischer Inhalt (bytegenau).
- Der Updatecheck (FindUpdate.aspx mit Versionskennung) meldete HTTP 404. Daraus wird keine Aussage über aktuellste Firmware abgeleitet.
- SHA-256: `d1b9a407fbc9aa063401d83caa934f1ad6ac866fe2fdc3dc1dc21e65870f523e`
- MD5: `ef68a96aaf7be92bf136e9037cf408b4` (als Dateifingerabdruck, keine Signatur).
- Download-URL-Schema: [cweiske/find-update.php](https://github.com/cweiske/frontier-silicon-firmwares/blob/master/find-update.php).

Integrität des abgelegten Originals prüfen:

```sh
sha256sum -c SHA256SUMS
file firmware/original/*.isu.bin
```

## Analyseziele

- Firmware-Container und enthaltene Komponenten verstehen.
- Prozessorarchitektur und Firmware-Aufteilung bestimmen.
- Metadatenverarbeitung und Display-Anzeige identifizieren.
- DLNA-Audiopfad, Puffer und FLAC-Decoding untersuchen.
- Änderungen erst nach Klärung von Update-Integrität, Hardware-Kompatibilität und Wiederherstellung erwägen.

## Umgang mit dem Original

Binärdatei unverändert belassen. Keine Firmware anderer Modelle als Ersatz verwenden. Herstellerrechte bleiben unberührt; für private Analyse, nicht als öffentliche Firmware-Distribution gedacht.

## Referenzen

- [FSAPI Tools](https://github.com/MatrixEditor/fsapi-tools)
- [Firmware-Analyse-Dokumentation](https://matrixeditor.github.io/fsapi-tools/firmware-analysis.html)
- [Frontier Silicon Firmware-Archiv](https://github.com/cweiske/frontier-silicon-firmwares)

## Analysefortschritt

[Erste Offline-Analyse](analysis/README.md): LZO-Kern, eingebettetes Archiv, META-Code, Speicherbereiche, FSAPI-Node-Tabelle und Hinweise auf Spotify-, DMR- und FLAC-Pfade wurden untersucht.

[Vertiefte Analyse](analysis/deep-dive.md): vollständige Integritätsprüfung der erkannten Records, getrennte META-Startprogramme, FLAC-Fehlerbehandlung, Frame-Sync und konkrete DMR-Metadatenpfade.

[FLAC-Decoder-Vertiefung](analysis/flac-deep-dive.md): rekonstruierter Headerparser, Read-/Write-Callbacks, Bitratentelemetrie, FLAC-CRC-Tabellen und acht verifizierte, synthetische Testdateien.

[Playback- und Display-Analyse](analysis/playback-deep-dive.md): bestätigte FSAPI-Feldzuordnung, DMR-Anzeigecallbacks, Ereignisfilter und getrennte Cover-Abfrage.

[Abtastraten und Hardwaregrenzen](analysis/sample-rate-limits.md): FLAC-Guard, feste Resampler-Zielraten und Abgleich mit Modulunterlagen.

[I2S-Treiber](analysis/i2s-driver.md): Geräte-Lookup, Registerbasis und ratenabhängige Konfiguration; DAC-Typ nicht aus dem standardisierten Datenpfad ableitbar.

[Audio-Taktbaum und PLL](analysis/audio-clock-tree.md): verifizierte 24,576-MHz-Referenz, programmierbare PLL und Clock-Zweige; physische Zuordnung zum DAC noch offen.

[Spotify Connect und natives Lossless](analysis/spotify-native-lossless.md): nachgewiesene alte SDK-Qualitätsgrenze, 32-Bit-PCM-Übergabe, FSB-Pakettyp und offizielle SDK-Migrationsanforderungen.

[Spotify-Gerätefähigkeiten und mögliche Freigabe](analysis/spotify-capabilities.md): ZeroConf-Feldnamen aus der VR-120-Firmware, alte Capability-Nachricht, Abgleich mit offizieller SDK-API und Soloist; keine Server-Whitelist nachgewiesen.

[Spotify-Schnittstellen und Plattformvergleich](analysis/spotify-platform-comparison.md): 34 benannte SDK-Wrapper, separate Callback-Tabellen, verifizierte Vergleichsfirmwares mit SDK 3.166.69 auf FS2026-0500 und Grenzen des Vergleichs mit Venice X.

[Metadaten-Transport und Music Assistant](analysis/metadata-transport.md): DIDL-Lite-Parser, ICY-Ereignispfad, getrennte Spotify-API und Vergleich der vorhandenen Covela-Branches einschließlich Gapless-Experiment.

[SDK-Speicherbudget](analysis/spotify-memory-budget.md): statisch rekonstruierter 1-MiB-SDK-Speicher in vier Vergleichsfirmwares; keine bestätigte physische RAM-Größe.

[DLNA-Trackwechsel und Vorpufferung](analysis/track-transition.md): getrennte Endereignisse, Cue-Routine, vollständige DMR-UI-Brücke und dekodierte DIDL-Klassenbits; noch keine Laufzeitmessung.

- [External metadata audit (FSAPI and UPnP)](analysis/external-metadata-audit.md) – independent metadata update investigation, read-only.

[Content Browser und ContentDirectory](analysis/content-browser-metadata.md): korrigierte CB/PMS-Ereignisnummern, zwei Playlist-Klonpfade und nachgewiesene nicht implementierte externe Update-Callbacks.

[DMR-Warteschlange und externer Titelwechsel](analysis/dmr-queue-external-update.md): konkreter SetNext-DPQ-Add-Pfad, Befehlsdispatcher, keine nachgewiesene aktuelle DIDL-Änderungsaktion und lesendes LAN-Prüfwerkzeug.
