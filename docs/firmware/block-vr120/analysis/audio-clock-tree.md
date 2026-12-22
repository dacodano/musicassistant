# Taktbaum: System-PLL, Referenz und I2S

## Gesicherter Ausgangspunkt

In der originalen VR-120 Firmware setzen zwei unabhängig geladene Programme
die Frequenz des Systemkontexts (Gerät 6, Instanz 0) auf **24.576.000 Hz
(0x01770000)**:

- Audio-Start: b00f8590 → b00fa9ac, Lookup b00fa9bc, Konstantenaufbau
  b00fa9d8, Aufruf b00fa9dc → b012cd48 → 80039684.
- Applikation: b0453c70, Lookup b0453c80, Konstantenaufbau b0453c9c,
  b0453ca0 → b04ce6d4 → 80039684.
- 80039684 speichert den Wert in Kontext+4 und verzweigt zum
  Frequenzleser 800395d4. Der Audio-Kontext ist 0xb012ed60, der
  App-Kontext 0xb0688df0; beide verweisen auf MMIO 0x02047100.

Das beweist eine **konfigurierte Referenzfrequenz**, nicht die physische
Quarzbestückung oder den am DAC anliegenden MCLK.

## System-PLL

80039570..800395d0 liest Register 0x02047100:

| Bits | Funktion aus Firmware |
|---|---|
| 8:0 | Multiplikator N (Maske 0x1ff) |
| 21:16 | Teiler M (Maske 0x3f) |
| 29,30,31 | Wenn eines gesetzt, meldet der PLL-Frequenzleser 0 |

Berechnung: ganzzahlige Division der Referenz durch M, anschließend
Multiplikation mit N. Der Divisionshelfer 80010274 verzweigt in den nicht
enthaltenen ROM-Code 80002270. Seine Funktion ist aus den arithmetischen
Aufrufmustern stark ableitbar, nicht aus dem ROM-Body direkt bewiesen.
Der zusätzliche Record mit dem Helfer-Stub wird im Verifikationsskript
inklusive beider CRC16 geprüft.

Die Startsequenz b00f85bc → b00fabf8 programmiert M=1 (b00fad1c..24),
N=25 (b00fad30..38) und löscht Bits 29–31. Daraus berechnet die
Firmware 614.400.000 Hz PLL-Zwischenfrequenz. Das ist **nicht** der
CPU-Nenn- oder Audio-Mastertakt. Ein späterer Aufruf setzt den
Systemzweig auf PLL/4, also rechnerisch 153.600.000 Hz. Die
physische Zuweisung zu CPU oder Peripherie ist ohne Registerhandbuch
nicht eindeutig. Die generische PLL-Synthese 800393b8..80039528
sucht zudem Teiler und gerade Multiplikatoren mit kleinem Frequenzfehler.
Ihre aktive Verwendung wurde nicht belegt.

## Beim Start programmierte weitere Clock-Register

| MMIO | Feld / Wert | rechnerischer Takt | Code |
|---|---|---:|---|
| 0x02047104 | 23:20=1, 13:12=1, 9:8=2 | unbekannt | b00face0..b00fad10 |
| 0x02047130 | 29:28=1 (PLL-Auswahl) | 153.6 MHz (mit folgendem Teiler) | b00fad7c / 800396b8 |
| 0x02047108 | 5:0=4, 7=1 | 153.6 MHz | 800396e0..80039700 |
| 0x02047114 | 26:16=768, 30=1 | 32 kHz | b00fad88 / 8003952c |
| 0x02047140 | 29:28=0, 7:0=2 | 12.288 MHz | b00fad9c / 80039b60 |
| 0x02047138 | 10:0=2 | 12.288 MHz | b00fada8 / 800398c0 |
| 0x02047134 | 29:28=0, 24=0, 5:0=3 | 8.192 MHz | b00fadc0 / 80039994 |

Alle Frequenzen sind statische Berechnungen, keine Messwerte.
Der 32-kHz-Zweig könnte z.B. einem Niedrigfrequenztakt dienen;
er ist nicht als LRCK identifiziert. Ebenso sind die beiden
12.288-MHz-Zweige noch nicht sicher dem I2S-Ausgang zugeordnet.
Der zuvor identifizierte 10-Bit-Wert an 0x02047130[17:8] und Bit 23
betreffen einen separaten Mechanismus desselben Registers;
sie werden nicht mit der Source-Auswahl [29:28] gleichgesetzt.

## Auswirkung auf Hi-Res

Rein mathematische Verhältnisse, **keine bestätigten unterstützten Hardwaremodi**:

| LRCK | 24.576 MHz / f_s | 12.288 MHz / f_s |
|---:|---:|---:|
| 32 kHz | 768 | 384 |
| 48 kHz | 512 | 256 |
| 96 kHz | 256 | 128 |
| 192 kHz | 128 | 64 |

Der Referenztakt wäre folglich für sämtliche genannten 48-kHz-Familien
rechnerisch geeignet. 44.1/88.2/176.4 kHz brauchen andere Taktverhältnisse
oder eine aus PLL/Fractional-Clock abgeleitete Quelle; die Implementierung
dafür ist nicht belegt. Entscheidend für die tatsächliche Grenze sind
die erlaubten MCLK/BCLK/LRCK-Verhältnisse des I2S-Blocks, des externen DAC,
die Verbindung zwischen den einzelnen Taktregistern und dem I2S-Pin,
eventuelle DSP-/DMA-Grenzen und die Firmwarepfade.

Die bereits nachgewiesenen 48-kHz-Resampling-Stellen und der
I2S-Modusvergleich mit 32 kHz bleiben davon unberührt. Es ist nicht
nachgewiesen, dass eine Änderung des Sample-Rate-Checks 96 kHz aktiviert.
Auch die Bitbreite 24 Bit lässt sich aus dieser Taktanalyse nicht ableiten.

## Offene Zuordnungen

- Welcher der beiden 12.288-MHz-Zweige, oder ein unabhängiger Taktzweig,
  speist MCLK?
- Welche Bedeutung hat I2S 0x02017004 Bit 5 bei 32 kHz genau?
- Welche Hardwareteiler und Framebreiten unterstützen die I2S-Lanes?
- Ist der physisch bestückte DAC eindeutig identifizierbar?
- ROM-/Registerreferenz für FS1230 / Venice 6.5 oder passive Messung
  an gekennzeichneten MCLK/BCLK/LRCK-Testpunkten nötig, um die
  verbleibenden Zuweisungen mit Sicherheit zu schließen.

Keine Firmwareänderung, kein Flashen und keine Verbindung zum Gerät.

## Reproduzieren

```sh
python scripts/decode_clock_tree.py analysis-output/mapped analysis-output/core.bin > analysis/audio-clock-tree.json
```

Die JSON-Ausgabe enthält die exakten Opcode-Anker, konfigurierten Felder
und berechneten Takte. [Codeauszüge](audio-clock-code-excerpts.txt)
enthalten die Originaldisassembly der relevanten Abschnitte.
