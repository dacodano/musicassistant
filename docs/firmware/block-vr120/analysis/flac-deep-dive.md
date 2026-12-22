# FLAC-Decoder – vertiefte Rekonstruktion

Audited original: VR-120 FS2026-0500-0792.2.14.24.EX81323-1A9, 15.12.2026. Nur statische Analyse plus Offline-Testdateien; keine Messung oder Änderung am Verstärker.

## 1. Decoderstruktur und Zuordnung zur libFLAC-Familie

Die bisher nur anhand von Strings identifizierte FLAC-Implementierung ist jetzt über die Aufrufkette, das Datenlayout und die Prüfsummentabellen deutlich besser belegt. Vergleichsquelle ist der öffentlich zugängliche historische libFLAC-Quelltext (Android-Mirror, https://android.googlesource.com/platform/external/flac/+/fd4847848031c6642c9e47ab9e932de22f7f2972/libFLAC/stream_decoder.c und `bitreader.c` derselben Revision), Formatbeschreibung RFC 9639 (https://www.rfc-editor.org/rfc/rfc9639.html). Die exakte eingebettete libFLAC-Version ist weiterhin unbekannt. Die Referenzquelle dient einer strukturellen Zuordnung, nicht dem Nachweis identischer Firmware-Quellen.

| Adresse | Funktion (analystische Zuordnung) | Beleg |
|---|---|---|
| 0xb0108464 | FLAC-Wrapper, Decoder-Lebenszyklus | erstellt Decoder, registriert Callbacks, verarbeitet und setzt Zustand zurück |
| 0xb011296c | Decoder-Erzeugung | Aufruf bei 0xb0108478 |
| 0xb0116cd0 / 0xb0112bdc | Decoder-Initialisierung | Callback-Argumente, Speicherung in Decoderstruktur |
| 0xb010860c | Eingabe-Callback | registriert bei b01084b0, liest Daten aus Context-Buffer in angeforderter Länge |
| 0xb0108798 | Ausgabe-Callback | registriert bei b0108490, FLAC-Header/eingehende Sample-Zeiger, 32-Bit-PCM-Pakete |
| 0xb0108534 | Fehler-Callback | registriert bei b01084ac; bekanntes flacErrorCallback-Log |
| 0xb010db98 | Bitreader-Init | 8192 Byte Allokation, 2048 Wörter Kapazität |
| 0xb011349c | Metadata/Frame-Sync-Suche | fLaC, ID3, Sync-Präfix |
| 0xb011363c | Metadatenblock-Parser | 1/7/24 Bit Header, typabhängige Verarbeitung |
| 0xb0113c38 | STREAMINFO-Parser | 16,16,24,24,20,3,5,36 usw., Rate/Kanäle/Bittiefe |
| 0xb01149d8 | Frame-Reader | CRC-Initialisierung, Header-Lesen, Output-Allokation, Subframes und Frame-CRC |
| 0xb0114eb8 | Frame-Header | Blockgröße, Sample-Rate, Channel-Assignment, Bittiefe, CRC8 |
| 0xb0113238 | Output-Allokation | Blockgröße/Kanalzahl als Parameter, Speicherverwaltung |
| 0xb01157dc | Subframe-Dispatcher | Aufruf pro Kanal mit Bittiefe und Stereo-Kanalzuordnung |

Die Registrierung bei 0xb010848c..0xb01084c0 verbindet die drei konkreten Wrapper-Callbacks mit der FLAC-Decoderinitialisierung. Das ist erheblich stärker als unabhängig gefundene Funktionsstrings. Die Fehlerstatuswerte 0/3 passen damit noch besser zur libFLAC-API. Nicht alle Decoderzustände oder optimierten Subframe-Funktionen sind schon rekonstruiert.

## 2. Bittiefe, Sample-Rate und PCM-Umwandlung

Der Frame-Header-Decoder liest bei b011522c..b0115234 die drei Bittiefen-Bits (Maskierung 0x0e, Shift 1). Die Sprungtabelle b0115250..b011526c verzweigt:

| FLAC-Bitdepth-Code | tatsächliche Interpretation | Codeanker |
|---|---:|---|
| 0 | aus STREAMINFO übernommen, sofern vorhanden | b0115270 |
| 1 | 8 | b0115298 |
| 2 | 12 | b01152a4 |
| 3 | ungültig/reserviert | b01152dc |
| 4 | 16 | b01152b0 |
| 5 | 20 | b01152bc |
| 6 | 24 | b01152c8 |
| 7 | ungültig/reserviert in dieser Implementierung | b01152dc |

Ziel ist `decoder_private+0x480`. Die Felder +0x470, +0x474, +0x478, +0x47c, +0x480 entsprechen der Reihe nach Blockgröße, Sample-Rate, Kanalzahl, Kanalzuordnung und Bittiefe. Das wird zusätzlich durch die direkte Benutzung im Frame-Reader und in der Ausgabe bestätigt.

Im Ausgabe-Callback 0xb0108798 liest die Funktion die Bittiefe aus `frame_header+16`, berechnet `32-bps` (0xb01087cc/d0) und verschiebt Dekodierwerte entsprechend. Die Schleifen bei b010883c..b010886c und b0108874..b01088a4 arbeiten mit 32-Bit-Loads und -Stores, zwei Wörtern pro Samplezeitpunkt, zwei getrennten Pfaden für ein oder mehr als ein Kanal. Bei Mono wird der erste Kanal dupliziert, ansonsten werden zwei Kanäle verarbeitet. Bei 16 Bit ist der Shift 16, bei 24 Bit 8. Beide Bit-Tiefen sind explizite legale Headerwerte und durchlaufen dieselbe generische Ausgabe-Schleife. Das beweist nicht, dass die gesamte End-to-End-Kette bei beiden fehlerfrei ist; nachgelagerte PCM-Formate und Hardware-Ausgabe sind offen.

**Sample-Rate-Guard:** direkt zu Beginn des Ausgabe-Callbacks b01087a0..b01087c0 wird `frame_header.sample_rate - 6000` unsigned gegen `0xa410 = 42000` verglichen. Nur der Bereich 6000..48000 Hz erreicht den PCM-Pfad; sonst liefert der Callback 1 zurück (in libFLAC plausibel ABORT). Der innere FLAC-Headerparser hingegen erkennt u. a. Werte bis 192000 Hz. Dies ist ein konkreter **wrapper-spezifischer** Grenzwert, nicht pauschal ein Maximalwert aller VR-120-Eingänge oder anderer Audio-Codecs. Keine dynamische Gerätevalidierung.

## 3. Puffer, CRC und Bitratenberechnung

- b010db98..b010dbc0: initialisiert einen Bitreader mit **8192 Byte / 2048 32-Bit-Wörtern**. Der Decoder lädt laufend Eingabedaten über den Read-Callback nach; dieser Wert ist nicht die maximal erlaubte FLAC-Framegröße. Bei b010871c..b0108758 wird die kleinere angeforderte/verfügbare Datenmenge übernommen und der Zeiger inkrementiert. Prüfen, ob problematische Frames einen Nachfüll-/Grenzfall triggern.
- Frameblockgrößen: b0114f98..b0115050 dekodiert die Standard-Cases (192, 576×2^n, 256×2^n, explizite Blockgröße per 8/16-Bit-Feld; siehe b01154xx). Der Frame-Reader übergibt Blockgröße und Kanalzahl bei b0114a74..b0114a84 an 0xb0113238. Diese Routine vergleicht vorhandene Kapazität und Kanäle mit Bedarf; bei Bedarf neue Allokation, pro Kanal ein auf 32-Bit-Worte dimensionierter Ausgabebereich (Blockgröße+4)*4 Byte plus separate Arbeitsdaten. Kein fixer 4096-Sample-Frame als Grenzwert nachgewiesen. Speicherkapazitäts-/Allokationsfehler sind weiterhin plausible Hypothesen.
- Verifizierte CRC-Tabellen, unabhängig reproduziert mit `scripts/verify_flac_tables.py`: CRC8 Poly 0x07, 256 Einträge à 1 Byte bei 0xb0272460; CRC16 Poly 0x8005, 256 Einträge à 4 Byte bei 0xb0272560. Beide exakt bytegleich mit den algorithmisch generierten Tabellen. Benutzt u. a. in Header-CRC-Check b0115608..b0115620 und Frame CRC-Verarbeitung b01149f4 ff.; Code b010dca0 liest die CRC16-Tabelle. Das passt zum standardisierten FLAC-Format, nicht zu einem proprietären FLAC-Sonderformat.
- **Bitratentelemetrie** b0108924..b0108970: aus Blockgröße × 1000 / Sample-Rate wird eine akkumulierte Dauer (ms) gebildet. Bei >499 ms wird, plausibel aus der im Read-Callback akkumulierten Bytezahl × 8000 / Dauer, ein Bitratewert in Wrapper-Kontext+272 geschrieben und der Zeitraum neu gestartet. Der kleine Getter b0107ea8 liest dieses Feld, Aufrufer b00f93cc / b00f93f8 teilt Ergebnis durch 1000. Das stimmt mit Bit/s bzw. kbit/s überein. Divisionshelper ist ein externer Stub, Operanden und Verwendung plausibilisieren ihn. In dieser Sequenz ist **keine Bitratenobergrenze**: Berechnung und Ausgabe, nicht der Abbruch anhand einer Maximalbitrate. Weitere mögliche Limits an anderen Stellen bleiben offen.

44.1 kHz × 2 × 16 Bit = 1411.2 kbit/s unkomprimiertes PCM, vor FLAC-/Protokoll-Overhead. Bei solchen Dateien sollte eine gemeldete Bitrate über 1500 kbit/s deshalb separat verifiziert werden (tatsächliche Sample-Rate, Bit-Tiefe, Kanäle, Messintervall). 24-Bit-Stereo-PCM bei 44.1 kHz: 2116.8 kbit/s. Komprimierte FLAC-Bitraten variieren mit Inhalt und Framing. Durchschnittliche Dateibitrate ist nicht die einzelne Framebitrate.

## 4. Kontrollierte Testdateien (noch nicht am Block getestet)

Im Projekt unter `analysis-output/flac-tests/` liegen acht selbst erzeugte, 8 Sekunden lange FLAC-Dateien mit niedrigem Signalpegel; keine fremden Musikaufnahmen. Erzeugung: `python scripts/make_flac_tests.py analysis-output/flac-tests` (FFmpeg/FFprobe erforderlich).

- Sechs `paired`-Dateien: 16/24 Bit bei Blockgrößen 1152, 4096, 8192, jeweilige Kompressionsstufe 5. Alle sechs dekodieren am Rechner **exakt dieselben** normalisierten s32-PCM-Bytes. Die tatsächliche Bit-Tiefe und Blockgröße aus STREAMINFO sowie Paketdauer werden überprüft.
- Zwei `detail`-Dateien: echtes 24-Bit-Signal mit variierenden unteren acht Bits, Blockgröße 4096; Kompressionsstufe 0 bzw. 8, beide liefern untereinander identische Samples. Diese beiden sind nicht bitgleich mit den sechs paired-Dateien. Ziel ist eine andere Auslastung auch oberhalb 1500 kbit/s in einzelnen Frames.
- Zeitprofil: 0–2 s Ton, 2–4 s Ton mit Rauschen, 4–6 s Rauschen, 6–8 s Ton. Niedriger Signalpegel. Die Testdateien klingen absichtlich nicht wie Musik; zunächst niedrige Lautstärke wählen.
- `flac-test-manifest.json`: überprüfte Parameter, durchschnittliche und maximale Frame-Bitrate, maximale Framegröße, Anzahl Frames >8192 Byte, dekodierte PCM-Hashes, Datei-Hashes. Exaktes Audio verifiziert durch fehlerfreies FFmpeg-Decode und bytegleichen s32-Vergleich zur erzeugten Quelle.

Praktischer Test am VR-120, zunächst USB (keine MA- oder Firmware-Änderung), danach dieselben Dateien direkt als DLNA und zuletzt Flow, falls gewünscht. Notiere für jede Datei **Aussetzer ja/nein**, Zeitpunkt und ob Wiedergabepuffer angezeigt wird. Erst 16-/24-Bit-Paare bei b1152, dann b4096, dann b8192; anschließend beide Detail-Dateien. Während der Wiedergabe keine Lautstärkeerhöhung, kein Flashen. Bei einem Vergleich möglichst alle Dateien direkt und ohne Resampling abspielen.

Auswertung: Falls b1152 läuft, größere Frames aber stocken (insbesondere einige Frames >8192 Byte), spricht das für eine Abhängigkeit von Frame-/Nachfüllgröße, beweist sie aber noch nicht. Falls 16 Bit stockt und bitgleiches 24 Bit läuft, ist der Sample-Inhalt nicht die Erklärung; Header, Encoder-Verhalten, Parser/PCM-Pfad und Framing bleiben Kandidaten. Wenn USB stabil und DLNA instabil ist, zuerst Transport/Buffering untersuchen; wenn beide gleich scheitern, weiter im gemeinsamen Audiopfad suchen. Synthetisches Testmaterial kann reale Datei-Besonderheiten (Metadaten/Picture, variable Blockgrößen, ungewöhnliche LPC-Parameter) nicht vollständig abdecken. Für die endgültige Diagnose eine original problematische FLAC-Datei bzw. einen legal nutzbaren Ausschnitt bereitstellen.

## 5. Nächste statische Schritte

- Bitreader-Nachfüllroutine vollständig verfolgen, insbesondere Restbytes/32-Bit-Wortgrenzen.
- Rice-/LPC-/fixed-subframe-Dispatch und Dekoder-Speicherallokator rekonstruieren, konkrete Frame-Varianten anhand realer Problemdatei identifizieren.
- Callback der PCM-Paketübergabe bis I2S und in die State-/Event-Verarbeitung nachvollziehen.
- Bitratetelemetrie/Fehlerwerte bis zur UI/FSAPI verfolgen. Keine Firmware-Patches, keine Signaturumgehung, keine Flash-Versuche ohne gesonderte Planung/Recovery.
