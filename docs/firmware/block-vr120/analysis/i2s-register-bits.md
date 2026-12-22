# I²S-Registerbelegung und Systemtakt – VR-120 (15.12.2026)

Statische Analyse von FS2026-0500-0792.2.14.24.EX81323-1A9.
Keine Firmwareänderung, kein Zugriff auf Register eines laufenden Geräts.

**Ergebnis:** Die Bit-Packing-Funktion für neun I²S-Register wurde vollständig
als Datenfluss abgebildet. Die Funktionen einiger Bits sind aus tatsächlichen
Codepfaden ableitbar. Das bedeutet NICHT, dass die physikalischen Funktionen
aller Registerfelder anhand eines Hersteller-Registerhandbuchs bestätigt wären.

## 1. I²S-Block 0x02017000

Die Geräte-Lookup-Routine 0x8003191c findet (0x14,0) bei
0xb012f630, Kontext 0xb012e6bc, dort Hardwarebasis 0x02017000.
Die Routine 0xb00fc868 kopiert zunächst 0x114 = 276 Bytes Konfigurationsdaten
an Kontext+16 (Stub 0xb012ca58 -> memcpy-artige Routine 0x8002d934).
Anschließend packt sie die einzelnen Wörter in das gemeinsame Kontrollregister
und acht wiederholte Kanalregister. Der Konfigurationsblock befindet sich bei
0xb0146e0c; die Konfiguration aus 0xb010051c mit Argument 0x181
verändert einige seiner initialen Felder.

### Gemeinsames Kontrollregister 0x02017004 (Schreibstelle 0xb00fca38)

| Bit(s) | Maske | Quelle (Byteoffset im Konfigurationsblock) | Nominal | Semantik |
|---|---|---|---|---|
| 0 | 0x0001 | Konstante 1 | 1 | beim Start ggf. 0→1 gepulst, globale Freigabe/Restart-Kandidat |
| 1 | 0x0002 | +8, bit 0 | 0 | gleichzeitig in allen A-Registern Bit 8 |
| 2 | 0x0004 | +20, bit 0 | 0 | aus Softwaremodus 0x181, Bit 1 |
| 3 | 0x0008 | +16, bit 0 | 1 | aus Softwaremodus 0x181, Bit 0 |
| 4 | 0x0010 | +4, bit 0 | 1 | unbenannt |
| 5 | 0x0020 | +0, bit 0 | 0/1 | Flag für Rate exakt 32000 Hz |
| 6 | 0x0040 | +24, bit 0 | 1 | unbenannt |
| 7–8 | 0x0180 | +12, bits 0–1 | 2 | unbenannt |
| 9 | 0x0200 | +32, bit 0 | 0 | unbenannt |
| 12–13 | 0x3000 | +28, bits 0–1 | 0 | unbenannt |

Übrige Bits werden vom Packer auf 0 gesetzt; nicht als reserviert nachgewiesen.
Bit 0 wird zusätzlich bei 0xb00fd1e8 gelöscht und bei 0xb00fd1f8 gesetzt.

Bei 0xb0100d60 vergleicht I2SRecvData den PCM-Ratenwert auf exakt 32000 Hz.
0xb0100d84 schreibt das neue Flag und 0xb0100d88 übernimmt die Konfiguration
nur bei geändertem Zustand. Die statisch errechneten Wörter:

- Flag = 0 (z. B. 48000, aber kein separater Test auf 48000): **0x00000159**
- Flag = 1 (32000): **0x00000179**
- XOR-Differenz: **0x20**, ausschließlich Bit 5.

Der elektrische Effekt des Bits (LRCK-Teiler, Clock-Domain, Formatwahl etc.)
bleibt offen. Ein Ratevergleich ungleich 32000 ist kein Nachweis,
dass jede andere Rate als 48 kHz physikalisch ausgegeben wird.
Die Routine ruft nach einer Neukonfiguration bei 0xb0100d90
auch 0xb0100628 auf; diese leitet abhängig vom Zustand u. a. den
unten beschriebenen Queue-Cleanup mit Bit-2-Puls ein.

### Wiederholte Register A und B, Abstand 0x20

i = 0,1,2,3; j = 4*i, jeweils unabhängig in der Packing-Schleife.

| Bit(s) | Quelle A (Basis+0x84+0x20*i) | Quelle B (Basis+0x8c+0x20*i) |
|---|---|---|
| 0 | nicht vom Packer gesetzt; gezielt Freigabe/Stop | +260+j, bit 0 |
| 1 | +132+j, bit 0 | +244+j, bit 0 |
| 2 | nicht vom Packer gesetzt; Cleanup-Puls | +228+j, bit 0 |
| 3 | +116+j, bit 0 | 0 im Packer |
| 4–7 | +100+j, bits 0–3 | 0 im Packer |
| 8 | +8, bit 0 (gemeinsam) | +212+j, bit 0 |
| 9 | +84+j, bit 0 | +196+j, bit 0 |
| 10 | +68+j, bit 0 | +180+j, bit 0 |
| 11 | +52+j, bit 0 | +164+j, bit 0 |
| 12 | +36+j, bit 0 | 0 im Packer |

Andere Bits im gepackten Wort 0. Die 4-Bit-Werte für A[7:4]
werden von der Setup-Routine aus Softwaremodus[6:3] gezogen
(ausschließlich die ersten drei Register A). Ob darin Wortlänge,
Frameformat oder DMA-Layout steckt, ist nicht nachgewiesen.

| i | A-Adresse | A gepackt | A nach Freigabe | Statusadresse | B-Adresse | B (bei Nullinitialisierung) |
|---|---|---|---|---|---|---|
| 0 | 0x02017084 | 0x140a | 0x140b | 0x02017088 | 0x0201708c | 0x1 |
| 1 | 0x020170a4 | 0x140a | 0x140b | 0x020170a8 | 0x020170ac | 0x0 |
| 2 | 0x020170c4 | 0x140a | 0x140b | 0x020170c8 | 0x020170cc | 0x0 |
| 3 | 0x020170e4 | 0x144a | 0x144b | 0x020170e8 | 0x020170ec | 0x0 |

A-Werte statisch vollständig aus gemappten Daten und Setup-Argument
berechnet, nicht gemessen. B-Werte sind konditional:
Der Bereich 0xb0146ea0–0xb0146f10 (112 Byte, Konfigurations-Offsets
148–259) fehlt in den reinen Nutzdaten-Records. Ein CRC-verifizierter
Typ-4-Deskriptor bei Core-Dateioffset 0x411348 beschreibt exakt diesen
Speicherbereich; Payload bei 0x4499b0 hat Typ 0x8004, Länge 6
und keine Nutzdaten. Das entspricht einem wahrscheinlichen Nullfüll-/BSS-Record,
die genaue Loader-Semantik ist noch nicht durch Disassembly verifiziert.
Ohne diese Annahme sind in B jeweils die Bits 1,2,8–11 unbekannt
(Maske 0xf06). Die Bit-0-Werte 1,0,0,0 sind direkt gemappt.

### Verhalten statt bloßer Feldzuordnung

- A Bit 0: 0xb00fcab8..0xb00fcb08 löscht das Bit bei allen vier
  Registern. 0xb00fd2a8..0xb00fd2ec setzt es nach erfolgreicher
  Transferinitialisierung. **Kanal-/Transferfreigabe** ist damit
  aus dem Verwendungskontext stark gestützt.
- A Bit 2: 0xb00fd3c4 ruft die Queue-Cleanup-Kette auf und pulst
  danach in jedem A-Register Bit 2 von 1 auf 0. **Cleanup-/Reset-Puls**
  ist beobachtbar; ob konkret FIFO, Schieberegister oder ein anderer
  Teil zurückgesetzt wird, bleibt offen.
- Basis+0x88 Bit 0: 0xb00fcb3c inkrementiert einen Ereigniszähler,
  prüft Bit 0 und erhöht bei gesetztem Bit einen separaten Zähler.
  Anschließend schreibt die Funktion null in die Statusregister.
  **Status-/Ereignisbit**, konkreter Ereignistyp nicht bestimmt.
- Initialisierung 0xb00fd020..0xb00fd18c: Die vier hier benutzten
  Gruppen starten bei +0x80/0xa0/0xc0/0x100, anders als beim
  Packer/Start/Stop (+0x80/0xa0/0xc0/0xe0). Diese Abweichung
  ist tatsächlich im Maschinencode vorhanden und wurde nicht
  nachträglich vereinheitlicht. +0x90/b0/d0/110 erhalten 0xf07
  und unmittelbar danach null; Basis+8 erhält 1 und 0xfffffffe.
  Welche Test-/Reset-/Statusfunktionen sich dahinter verbergen ist offen.

Die vier wiederholten Gruppen passen zur Herstellerangabe, dass der
Chorus 3 FS1230 bis zu acht I²S-Audiokanäle ausgeben kann (Master und Slave).
Die Zuordnung je Gruppe zu genau zwei physischen Kanälen ist eine plausible,
aber bislang nicht bestätigte Interpretation.
Quelle: https://www.electronicsdatasheets.com/download/52b3220de34e24a51da61d02.pdf?format=pdf

## 2. Zweiter Hardwareblock und allgemeine Taktsteuerung

Der Treiber ruft in 0xb00fcf88 den Geräte-Lookup mit (6,0) auf.
Tabelleneintrag 0xb012f60c verweist auf Kontext 0xb012ed60,
dessen erstes Wort 0x02047100 lautet.

- 0xb00fcfa0 ruft über Stub 0xb012cc70 die Routine 0x80039d1c mit
  Gerätetyp 0x14, Instanz 0, Wert 0xf auf. Jump-Table-Pfad
  0x80039d68 → 0x80039ee4 setzt Bits [21:20] von
  **0x02047150** auf 3 (0xf & 3), übrige Bits erhalten.
- 0xb00fcfb0 ruft über Stub 0xb012cc68 die Routine 0x8003a368 mit
  Typ 0x14, Instanz 0 auf. Jump-Table-Pfad
  0x8003a3b8 → 0x8003a538 → 0x8003a7d4 setzt Bits [21:20] von
  **0x02047160** auf 1 in zwei Read-Modify-Write-Schritten.
  Beide Zugriffe sind geräteabhängiges Setup. Die genaue Bedeutung
  als Clock-Gate, Pin-Multiplexer oder andere Systemkonfiguration ist offen.

Separat: 0x80031ffc..0x8003206c initialisiert den gemeinsam genutzten
Systemdienst. Es führt denselben Lookup (6,0) aus und speichert
den ermittelten Kontext in GP-0xc5c (dieser Slot ist im Firmwareabbild
zunächst 0). Damit lässt sich trotz der Null im statischen Slot der
tatsächliche Hardwarebasiswert rekonstruieren.

**0x02047130** (Basis+0x30):

- Bits 17:8: 10-Bit-Parameter (Maske 0x0003ff00).
- Bit 23 (0x00800000): vor Parameterwechsel gelöscht, anschließend gesetzt.
- 0x80031cdc..0x80031d6c: schreibt den Parameter; in 0x80031dd4..0x80031e04
  wird dieser nur bei gesetztem Bit 23 zurückgegeben, sonst 0.
- 0x80031ba4 wählt Codes 0, 0x22c, 0x2f5, 0x300, 0x355, 0x359
  anhand Client-ID und Modus. 0x80031c64 durchläuft 25 Client-Slots.
- Im Audio-Pfad 0xb00f8d28: Route 2/3 fordert Client 6, Modus 4;
  andere nicht-null Route Client 6, Modus 0. Die Codeauswahl für
  Client 6 liefert bei Modus 4 den Wert 0, andernfalls 0x359.
  Das ist eine allgemeine, clientabhängige Systemkonfiguration und
  keine explizite PCM-Samplerate-Auswahl.
- Es gibt **keinen** Beweis, dass dieser Parameter direkt die Audio-PLL
  oder den MCLK-Teiler steuert. Daher keine Umrechnung in Hertz,
  keine erfundenen Chip-Registerbezeichner.

## 3. Konsequenz für 96 kHz / 24 Bit

Softwareseitige 48-kHz-Grenze im FLAC-Wrapper und feste Resampler-Zielraten
sind bereits belegt (sample-rate-limits.md). Die neue Untersuchung
beweist zusätzlich den direkten ratenabhängigen I²S-Registerzugriff
(32k-Sonderfall) und rekonstruiert den Systemregisterpfad.
Sie findet **keinen belegten 96-kHz-Modus am I²S-Ausgang**.
Das beweist weder, dass der FS1230 grundsätzlich auf 48 kHz limitiert ist,
noch dass die Platine von Block höhere Raten ausgeben kann.

Für eine sichere Zuordnung der restlichen Bits fehlt das vollständige
Hardware-Registerhandbuch des FS1230 bzw. eine Messung von MCLK, BCLK und
LRCK auf der tatsächlichen Platine. Der DAC bleibt separat zu identifizieren.
Die bloße Existenz eines 10-Bit-Felds ist kein Nachweis höherer Abtastraten.

## 4. Reproduktion

```sh
python scripts/decode_i2s_registers.py analysis-output/mapped analysis-output/core.bin
```

Die Ausgabe entspricht i2s-register-map.json; Codeanker werden gegen
Original-Instruktionswörter validiert. i2s-register-code-excerpts.txt
enthält die zugehörigen Disassemblerbereiche. Das bisherige Mapping erfasst
nur eine Teilmenge des Containers (unmittelbar anschließende Typ-0-Records).
Eine ergänzende Prüfung entdeckte 16 weitere CRC-valide Typ-0-Records
mit Sprung zu einem anderen Deskriptor und 467 CRC-valide Typ-4-Records.
Diese sind in dieser Revision nicht pauschal in den bisherigen Mapper
übernommen worden; der für den I²S-Konfigurationsblock relevante
Typ-4-Record ist gezielt validiert.

## Weiterführende Taktanalyse

Siehe [Audio-Taktbaum](audio-clock-tree.md): Systemreferenz und PLL-Felder sind rekonstruiert; die Audio-MCLK-Zuordnung bleibt offen.
