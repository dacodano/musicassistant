# Vertiefte Offline-Analyse – 15.12.2026

Fortsetzungen: [FLAC-Decoder-Vertiefung](flac-deep-dive.md), [Playback- und Display-Analyse](playback-deep-dive.md).

Untersucht: ausschließlich VR-120 `ir-mmi-FS2026-0500-0792.2.14.24.EX81323-1A9`. Adressen sind rekonstruierte Zieladressen des ISU-Kerns. Keine Laufzeitmessungen, kein Schreibzugriff auf das Gerät. Funktionsnamen sind, sofern nicht als Literal angegeben, analystische Beschreibungen.

## 1. Update-Integrität

`integrity.json` ist das Ergebnis von `scripts/verify_integrity.py`.

- Header 124 Bytes; Offset 0x6c, 16 Bytes: MD5 des vollständigen Restes ab Offset 124. Abgelegter und berechneter Wert `9a6909c9247a68042fd39328f1110f58` identisch.
- Alle 3.012 erkannten 20-Byte-Deskriptoren und 3.012 zugehörigen Nutzdatenrecords bestehen die CRC-Prüfung. Das stärkt die frühere Zuordnung der Speicheradressen erheblich.
- Deskriptor: fünf Little-Endian-Wörter, erstes 0x00140000, zweites Folgeoffset, drittes Zieladresse, viertes Datenrecord-Offset. Low16 des letzten Wortes ist gesamte Datenrecord-Länge. Die letzten zwei Bytes des Deskriptors sind die Big-Endian-CRC. Datenrecord: LE16 0x8000, LE16 Gesamtlänge, Nutzdaten (Länge minus 6), Big-Endian-CRC. Berechnung jeweils über alle Bytes vor der CRC: `binascii.crc_hqx(data, 0xffff) ^ 0xffff` (CRC-16/GENIBUS-Parameter).
- MD5 und CRC sind Integritätsprüfungen, keine Authentizitätsnachweise. Zusätzliche Signatur, Bootloader-Anforderungen, Hardwarevarianten und Recovery-Verfahren sind nicht überprüft.

## 2. Zwei getrennt initialisierte META-Programme

| Anker | Audio/Decoder | Anwendung/Netzwerk |
|---|---|---|
| Start | 0xb00f8000 | 0xb040b000 |
| Initialer A1GbP | 0xb01302e8 | 0xb068a378 |
| Initialer A0StP | 0xb0318000 | 0xb0fe1000 |
| Belege | FLAC-Callback, Frame-Sync, I2S | DMR, FSAPI, native Spotify-Metadaten |

Die ähnlichen Startup-Sequenzen und verschiedenen globalen Speicherbasen belegen zwei eigenständig initialisierte Codebereiche. Exakte Ausführungs-/Thread-Zuordnung und Interprozess-Kommunikation sind noch nicht rekonstruiert. Keine Behauptung über zwei physisch getrennte Chips. Relevante Auszüge: `deep-code-excerpts.txt`.

## 3. Metadaten und Display

### Gemeinsame Feldaktualisierung

Routinenstart **0xb046a794** (0xb046a778 ist eine kleine benachbarte andere Routine). Die Funktion liest vier Eingabezeiger bei +0, +4, +8, +12. Vergleich und Kopie erfolgen mit begrenzten Längen; explizite NUL-Terminierung bei Änderung. Die String-Helfer sind noch nicht vollständig dekompiliert; Bezeichnung compare/copy ist aus Aufrufargumenten und Kontrollfluss abgeleitet.

| Eingabe | Zielpuffer | Vergleichslänge | Kopierlänge | Änderungsflag |
|---|---|---:|---:|---|
| +0 | 0xb0ad8e50 | 64 | 65 | D0.6 |
| +4 | 0xb0ad8e91 | 255 | 256 | D1.6 |
| +8 | 0xb0ad8f91 | 255 | 256 | D0.6 |
| +12 | 0xb0ad9091 | 255 | 256 | D0.6 |

Bei Änderung von +0, +8 oder +12 nutzt die Routine die FSAPI-ID `0x10304010` (play.info.name), bei Änderung von +4 `0x10304020` (play.info.text). Die Übergabe erfolgt an `0xb045dcb8`, die wiederum eine Node-Lookup-/Callback-Routine verwendet. Der vierte Feldpfad verzweigt bei Änderung direkt in den name-Event-Pfad. Keine Eins-zu-eins-Zuordnung der vier internen Felder zu title/album/artist/image behauptet, und der eigentliche Display-Renderer bleibt offen. Die Event-Aufteilung zeigt jedoch, dass bei Änderung eines weiteren Feldes auch ein name-Event ausgelöst werden kann, selbst wenn der erste String gleich geblieben ist.

Elf direkte CALLR-Referenzen in statischer Codeanalyse: b0425fe8, b0430878, b0431a20, b0431c2c, b0431c6c, b0431cd8, b043291c, b0432b1c, b0441fb0, b0444ffc, b046a368. Weitere indirekte Aufrufe sind möglich.

### DLNA und Spotify: unterschiedliche Pfade

- Mehrere `SetAVTransportURI` und `SetNextAVTransportURI` Codeanker; DIDL-Lite-Deserializer `CDS_DeserializeDidlToObjectEx` mit vier aufgelösten Referenzen.
- `dmrCtCmdDpqListAddItem` + Log `Added next URI and metadata` werden gemeinsam bei 0xb04e22e0/0xb04e22e4 an den Logging-Helfer übergeben. Statischer Nachweis, dass eine Queue-Operation für nächste URI *und* Metadaten vorgesehen ist. `dmrCtPmsCallback` 0xb04e2ae4, `dmrMtGenerateCallback` 0xb04de038. Diese Funktionen sind noch nicht vollständig dekompiliert.
- Ein konkreter Aufrufer der gemeinsamen Feldaktualisierung bei 0xb0430878 holt davor über die DMR-nahe Funktion 0xb04e17c8 mindestens zwei Eigenschaften (Selektoren 4/5). Letztere greift auch auf dasselbe globale DMR-Objekt wie der Queue-Code zu. Das ist eine deutlich engere Verbindung zum DMR-Weg als die bloßen Stringfunde; exakte Eigenschaftsnamen, Events zur Display-Aktualisierung und finale Verarbeitung eines Titelwechsels fehlen noch.
- Native Spotify-Anker `SpGetMetadata` bei 0xb05112b4, `MetadataChanged`-Logs bei 0xb0513f58 und 0xb0514264, fehlende Bild-URL bei 0xb0512d68. Native Spotify-Events sind nicht dasselbe wie die DLNA-Metadaten von Music Assistant. Native Spotify-Vorbis-/Download-Buffer-Strings sollten nicht ohne Codebezug dem DLNA/FLAC-Pfad zugeordnet werden.
- DLNA-Protokolltext bei Core-Offset 0x242604 nennt unter anderem `audio/flac`, `audio/x-flac`, `audio/wav`, `audio/mpeg`, `audio/mp4`, `audio/x-aac`, mehrere LPCM-Profile. Der FLAC-Teil nennt keine Bitrate oder Bit-Tiefe. Das Formatangebot ist keine Garantie für alle Streaming-Varianten.

Praktische Folgerung für MA: zuerst unveränderte URI-Metadaten, Next-URI-Metadaten sowie CDATA/escaped DIDL-Lite und `dc:title` getrennt prüfen; insbesondere Artist+Titel im tatsächlichen Titelfeld und eine wirkliche Track-Transition. Die Firmware enthält getrennte Wege für Titelinformationen und Folgetitel, aber ob die Anzeige im kontinuierlichen Flow-Stream aktualisiert wird, ist weiterhin offen. Es wurde keine MA-Änderung vorgenommen.

## 4. FLAC

### Konkrete Fehlerbehandlung

`flacErrorCallback`-Literal 0xb015f330 wird bei 0xb0108574 materialisiert und mit `%s: ...`-Log verwendet. Die zugehörige Funktion beginnt bei 0xb0108534 und bewahrt das zweite Argument in D0.5. Beobachteter Kontrollfluss:

- Status 3: Aufruf des gleichen Meldehelfers 0xb00fb8f8 mit Parametern 0x26, 0x102 und einem Byte aus dem Kontext bei Offset 260; anschließend Zähler zurücksetzen.
- Status 0: globalen 8-Bit-Zähler bei `0xb015f342` (GP + 0x2f05a) erhöhen, mit 10 vergleichen; Werte <=10 kehren zurück. Bei >10 wird der Helfer mit 0x26, 0x201 und Kontextbyte per Tailcall verwendet. Die numerische Berechnung ergibt 0xb015f342, auch wenn dieser RAM-Zustand nicht in den Update-Payload gemappt ist.
- Andere Statuswerte: Zähler löschen. Diese Meldungen sind noch nicht dem exakten sichtbaren Fehler zugeordnet.

Die öffentliche libFLAC-API definiert den Status 0 als LOST_SYNC und 3 als UNPARSEABLE_STREAM (siehe https://www.xiph.org/flac/api/stream__decoder_8h_source.html). Die Übereinstimmung mit dem beobachteten Callback und dem unten genannten Parser ist plausibel; die genaue libFLAC-Version und ABI-Zuordnung in der Firmware sind nicht endgültig bewiesen. Deshalb Codewerte getrennt von möglichen symbolischen Bedeutungen dokumentieren.

### Frame-Synchronisation / Container

Bei 0xb0113500 wird über GP+208 ein Zeiger auf `fLaC`/`ID3` geladen, über GP+216 (0xb01303c0) ein Zeiger auf das darin liegende `ID3`. Die Vergleiche laufen byteweise; nach einem erkannten ID3-Marker folgt ein weiterer Routineaufruf. Bei 0xb0113560 und 0xb01135a4: Test des ersten Bytes auf 0xff und `(zweites Byte >> 2) == 0x3e`, passend zur FLAC-Frame-Synchronisation 0xfff8..0xfffb. Sehr deutlicher Beleg eines klassischen FLAC-Parserpfads. Die detaillierte Frame-Header-, CRC-, Rice-Coding- und Subframe-Verarbeitung wurde noch nicht vollständig zugeordnet.

Weitere Anker für getrennte Fehlerklassen:

| Codeadresse | Original-Log-Literal |
|---|---|
| 0xb01173c0 | decoder input error!! |
| 0xb0117414 | decoder decode error!! |
| 0xb01174a0 | decoder write PCM error!! |
| 0xb0100b04 | i2sSendAudio(): [stream-ID = discardStreamId] => dropping buffer |
| 0xb0100d48 | I2SRecvData(): FSB_TYPE_DATA_PCM stream %u, type %u, channel %u, len %u |

Die getrennten Fehlerpfade zeigen, warum ein sichtbarer Pufferstatus nicht automatisch einen Netzfehler beweist. Der `discardStreamId`-Log zeigt eine beabsichtigte Puffer-Verwerfungslogik, beweist aber keine Ursache des aktuellen Problems. Keinen der generischen Fehlerpfade ohne weitere Aufrufanalyse eindeutig nur FLAC zuordnen.

### Arbeitsdiagnose

Dass dieselbe Datei über DLNA und USB an derselben Stelle stockt, spricht für eine gemeinsame Fehlerursache im Datei-/Decoder-/PCM-Pfad oder gemeinsamen Speicher, nicht ausschließlich für WLAN. 16-Bit und 24-Bit müssen bei identischem PCM-Material und *kontrollierten* FLAC-Encoderparametern getestet werden. Weder nominelle Bitrate, eine harte Grenze 1500/2000 kbit/s, die angebliche Belastbarkeit eines einzelnen Buffers noch die 16-Bit-Ursache sind aus dem Code bewiesen. Die Callback-Zählerschwelle 10 ist keine Bitratenschwelle.

Sinnvoller nächster Test: dieselbe 44,1-kHz PCM-Quelle bei 16 Bit und verlustfrei auf 24 Bit erweitert; FLAC-Blockgrößen beispielsweise 1152, 4096, 8192, getrennt Kompressionsstufe und eventuell variable Blockgröße; Dateien zunächst lokal auf gültige FLAC-Frames und identischen PCM-Inhalt prüfen. Dann über USB, normale DLNA-Datei und continuous Flow getrennt abspielen und zeitlich Fehler protokollieren. Kein Firmware-Flash nötig. Für eine Analyse eines konkreten Problemframes die originale FLAC-Datei bzw. einen legal nutzbaren Ausschnitt und die genaue Stelle sichern.

## 5. Reproduktion und Grenzen

- `scripts/extract_firmware.py`: entpackt und prüft das Original, jetzt zusätzlich Payload-MD5.
- `scripts/map_core.py`: Speicherzuordnung, jetzt sämtliche erkannten Deskriptor- und Daten-CRCs.
- `scripts/verify_integrity.py ORIGINAL CORE`: eigenständiger, rein lesender Prüfer, gibt JSON und Returncode aus.
- `deep-code-excerpts.txt`: relevante META-Codebereiche und direkte CALLRs zu Feldupdate; `deep-references.tsv`: heuristisch ermittelte konstante Referenzen mit Instruktionskette. Das Skript `scripts/trace_refs.py` ist kein Decompiler. Es verfolgt nur bestimmte Registeroperationen, schneidet bei Sprüngen und Calls ab, setzt bekannte GP-Basis für die beiden Images. Statische Daten können als Code fehlinterpretiert werden, und Referenzen können fehlen. Die im Bericht genannten Anker wurden zusätzlich anhand des jeweiligen Instruktionskontextes kontrolliert.

Disassembler siehe `README.md` in diesem Ordner. Von der Repository-Wurzel aus (Pfad zu objdump an eigene Installation anpassen):

```sh
python scripts/verify_integrity.py firmware/original/*.isu.bin analysis-output/core.bin
mkdir -p work/disasm
for file in analysis-output/mapped/*.bin; do
  base=$(basename "$file" .bin)
  work/metag-build/binutils/objdump -D -b binary -m metag -EL "--adjust-vma=0x$base" "$file" > "work/disasm/$base.txt"
done
python scripts/trace_refs.py > analysis/deep-references.tsv
```

Keine emulierte Firmware, kein vollständiger Quellcode, keine Hardware-/ABI-Verifikation, keine Flash- oder Update-Patches. Die nächste statische Priorität ist das Verfolgen des DMR-PMS-Metadata-/Transition-Events bis zur gemeinsamen Feldupdatefunktion und der FLAC-Fehlercodes bis zur Anwendung, anschließend Frame-Tests und Pufferdiagnose. Laufzeitprüfungen an der eigenen Hardware sind gesondert vorzubereiten.
