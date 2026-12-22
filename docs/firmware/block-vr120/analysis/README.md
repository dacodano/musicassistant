# Erste Offline-Firmwareanalyse – 15.12.2026

Fortsetzungen und präzisierte Befunde: [Vertiefte Analyse](deep-dive.md), [Playback und Display](playback-deep-dive.md).

## Gesicherte Befunde

- Original ISU: SHA-256 siehe `../SHA256SUMS`; 2.995.083 Bytes, unverändert.
- Header-Magic 0x1176, Headerlänge 124, ISU-Formatversion 1. Die Angabe „MeOS version 1“ von file ist **keine gesicherte OS-Release-Version**.
- LZO-komprimierter Programmkern: Offset 0x592c, 2.693.684 Bytes. Entpackt auf exakt den im Header-Feld DecompSize erwarteten Wert: 5.174.216 Bytes. SHA-256 d1caa7e4f2bd5f0913af5ca99c4f1bab5f0ab3f3b292671c46c20dd3c90c71ec.
- FSH1-Dateiarchiv: Offset 0x2981dc. 25 Dateien, alle mit der deklarierten Länge extrahiert; darunter DLNA-Icons, HTML/JS einer eingebetteten Weboberfläche und WLAN-Datei sd8782_uapsta.bin. Keine vollständige grafische Anzeige-Engine als separate Webdatei gefunden.
- 3.012 mit ihren Datenheadern übereinstimmende Speicher-Datensätze; 501 zusammenhängende Adressbereiche, keine Überschneidungen, 5.050.068 rekonstruierte Nutzdatenbytes. Unbekannte Record-Typen und Lücken werden bewusst nicht als Code interpretiert.
- Architektur: META (Imagination Technologies), passend zum Venice 6.5/Chorus 3 FS1230 laut Produktdaten. GNU binutils 2.44 wurde lokal für metag-elf gebaut. Plausible Instruktionen, Sprünge, Funktionsaufrufe und auflösbare String-Adressen belegen die Adressrekonstruktion und Architektur. Ein vollständiges ELF/Quellcode/Bootloader-/Flash-Abbild ist nicht vorhanden.

## 1. Metadaten / Display

Konkrete Anker siehe `targets.tsv`, `fsapi-node-table.tsv` und `metadata-node-disassembly.txt`.

| FSAPI-Node | interne ID aus der Tabelle |
|---|---|
| play.info.name | 0x10304010 |
| play.info.text | 0x10304020 |
| play.info.artist | 0x10304040 |
| play.info.album | 0x10304050 |
| play.info.graphicuri | 0x10304060 |

Der Code bei 0xb046a8fc/0xb046a910 referenziert die IDs für name und text und übergibt sie an dieselbe Routine 0xb045dcb8. Unmittelbar davor werden Daten verglichen und offenbar in unterschiedliche Speicherfelder kopiert. Das ist ein belastbarer Ausgangspunkt für die Verfolgung der internen Feldaktualisierung und ihrer Benachrichtigung; **die genaue Funktion und die Verbindung zur Display-Renderlogik sind noch unbestätigt**.

DLNA/DMR: SetAVTransportUri, SetNextAVTransportUri, CDS_DeserializeDidlToObjectEx und PMS_EVT_METADATA_UPDATED gefunden. Die Firmware verarbeitet einen DIDL-Lite-Kontext sowie separate aktuelle und nachfolgende Metadaten; die bloße Existenz dieser Bezeichner beweist jedoch nicht, dass die Anzeige jeden Wechsel übernimmt.

Spotify: SpGetMetadata sowie zwei Codeverweise auf die Meldung zu MetadataChanged wurden identifiziert (0xb0513f4c und 0xb0514258). Diese sind Log-/Ereignis-Anker, keine vollständige Rekonstruktion des Spotify-Pfades. Insbesondere ist der native Spotify-Connect-Modus auf dem Block vom DLNA-Stream aus Music Assistant zu unterscheiden.

Nächster Schritt: Die Aufrufer der internen name/text-Routine und die Display-Auswahl im DMR-Modus identifizieren. Erst dann klären, wie Artist und Title sinnvoll kombiniert und bei Titelwechsel neu dargestellt werden können.

## 2. FLAC und Puffer

- FLAC-Datenformatmarker FSB_TYPE_DATA_FLAC; Bezeichner FSDEBUG_COMP_FLACREF, FSDEBUG_COMP_FLAC und flacErrorCallback.
- Puffer-/Zustandsanker: ACTIVE_BUFFERING, PMS_EVT_TRACK_UNDERFLOWED, PMS_EVT_TRACK_DECODER_ERROR.
- Die Oberfläche enthält das deutsche Literal „Wiedergabe-Puffer“ bei Core-Offset 0x2612f8, rekonstruierte Adresse 0xb06dbcec.
- Der Decoder wurde **noch nicht** dekompiliert; genaue Implementierung, Versionsnummer, Blockgrößen und 16-/24-Bit-Grenzen sind nicht belegt. Insbesondere gibt es bisher keinen Nachweis eines festen Limits von 1.500 bzw. 2.000 kbit/s.
- In früheren Tests stotterten einige FLAC-Dateien auch am USB-Eingang an den gleichen Stellen. Deshalb zuerst Decoder/Frame-Verarbeitung bzw. gemeinsame angelegte Puffer untersuchen, nicht nur Netz-Durchsatz.
- Reproduzierbare spätere Testmatrix: gleiche PCM-Quelle bei 44,1 kHz, verschiedene Bit-Tiefen und FLAC-Blockgrößen/Kompressionsstufen, zuerst offline vergleichen. Kein geändertes Firmware-Image flashen.

## Reproduktion (Python 3)

Vom Repository-Stamm aus:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements-analysis.txt
sha256sum -c SHA256SUMS
python scripts/extract_firmware.py firmware/original/*.isu.bin analysis-output
python scripts/map_core.py analysis-output/core.bin analysis-output/mapped
```

Die Extraktions- und Mapping-Skripte prüfen vor Verarbeitung die bekannten Original- bzw. Core-Prüfsummen. Das Ausgabe-Verzeichnis ist generiert und nicht Teil des Git-Index. Die ZIP-Arbeitskopie enthält es zur direkten Weiterarbeit.

META-Disassembler: GNU binutils 2.44, Quellarchiv von https://ftp.gnu.org/gnu/binutils/binutils-2.44.tar.xz. Lokaler Cross-Build:

```sh
mkdir metag-build && cd metag-build
../binutils-2.44/configure --target=metag-elf --disable-gdb --disable-gdbserver --disable-gas --disable-ld --disable-gold --disable-sim --disable-gprof --disable-nls --disable-werror --disable-gprofng
make -j"$(nproc)" MAKEINFO=true all-binutils
binutils/objdump -i
```

Beispiel (bei zugehöriger Pfadangabe zum Repository):

```sh
binutils/objdump -D -b binary -m metag -EL --adjust-vma=0xb040b000 --start-address=0xb046a778 --stop-address=0xb046a944 analysis-output/mapped/b040b000.bin
```

Die Code-Auszüge sind statische Analyse, keine durchgeführten Änderungen oder belastbaren Laufzeitmessungen. Die Herstellerrechte bleiben unberührt. Keine Daten an das Gerät gesendet.

## Quellen zum Format und Prozessor

- https://matrixeditor.github.io/fsapi-tools/firmware-analysis.html
- https://matrixeditor.github.io/fsapi-tools/firmware-structure.html
- https://github.com/cweiske/frontier-silicon-firmwares
- https://fccid.io/m/48838a37ce19233dbfe52640ae1bebcb5e95aff88cc3385e7b9b6dee0d59c3b5.pdf (Venice 6.5 FS2026-5 Product Brief)
- https://www.electronicsdatasheets.com/download/52b3220de34e24a51da61d02.pdf?format=pdf (Chorus 3 FS1230 Product Brief)
