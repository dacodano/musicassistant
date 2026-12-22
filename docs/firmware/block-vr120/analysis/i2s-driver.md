# I2S-Treiber und DAC-Identifikationsgrenzen – 15.12.2026

Statische Rekonstruktion aus originaler VR-120-Firmware. Keine
Änderungen an Hardware oder Firmware, keine Registerzugriffe am Gerät.

Der mögliche CS4344 ist ein Hardware-Mode-DAC ohne I2C/SPI-Steuerbus.
Auf seinen zehn Pins liegen unter anderem SDIN, DEM/SCLK, LRCK und MCLK,
aber kein Chip-ID- oder Registerleseanschluss. Sein serielles Audioformat
ist I2S und er bestimmt den Betriebsbereich aus der Taktrate und dem
Taktverhältnis. Die Firmware könnte daher grundsätzlich auch andere
I2S-kompatible DACs mit genau demselben Treiber versorgen. Quellen:
https://www.mouser.com/datasheet/2/76/CS4344-45-48_F2-472818.pdf (S. 4, 12)
und https://statics.cirrus.com/pubs/appNote/AN248-1.pdf (S. 3).

## Konkreter Treiberpfad

- 0xb00f8c74: Kontext 0xb0305d70, Argument 0xc, Sprung zu
  0xb01007bc. Letztere Routine registriert über 0xb00fd598
  den Callback 0xb01008dc und liest einen Kontextparameter bei
  +212. Initialwert dieses Parameters 0xb0307120.
- 0xb00fd598 ruft 0xb012c9f0 mit (0x14, 0) auf. Der Stub
  springt zum gemeinsamen Dienst bei 0x8003191c, der eine Tabelle
  dreier 32-Bit-Wörter (Gerätetyp, Instanz, Kontextzeiger)
  bei GP-0xd54 durchsucht. Mit Audio-GP 0xb01302e8 ist dies
  0xb012f594. Der Eintrag (0x14, 0) bei 0xb012f630
  liefert 0xb012e6bc. Dessen erstes Wort beträgt 0x02017000.
  In der Initialisierung und im weiteren Treiber werden Offsets
  ab diesem Basiswert direkt gelesen oder geschrieben.
- 0xb01007f4/f8 setzt die nominale Konfiguration über 0xb010051c
  mit Argument 0x181. Die Routine zerlegt Bitfelder und setzt
  entsprechende Wörter im Konfigurationsblock GP+0x16b24 =
  0xb0146e0c. 0xb00fd4fc leitet diesen Block an 0xb00fc868,
  welcher Bits der Eingabestruktur in Registerwörter packt.
- Bei 0xb00fca38 wird das aus den ersten neun Konfigurationswörtern
  gebildete Wort direkt nach Basis+4 (0x02017004) geschrieben.
  Weitere Konfigurationsregister liegen bei +0x84/a4/c4/e4 sowie
  +0x8c/ac/cc/ec. Initialisierung und Transfersteuerung folgen
  unter anderem bei 0xb00fd020 ff. und 0xb00fd1a8 ff.
- Die I2S-Empfangsroutine mit Original-Log I2SRecvData bei
  0xb0100cf4 prüft bei 0xb0100d60 den PCM-Ratenwert auf exakt
  32000 Hz. Bei Wechsel des Vergleichsergebnisses wird das erste
  Wort des Konfigurationsblocks mit dem booleschen Ergebnis
  überschrieben und der Registerpacker erneut aufgerufen.
  Der Packer verschiebt dieses Bit in Bit 5 des Worts an
  0x02017004. Statische Auswertung der initialen
  Konfigurationsdaten und des Arguments 0x181: 0x159 bei Flag 0,
  0x179 bei Flag 1. Das belegt einen ratenabhängigen
  Konfigurationszweig; die Bedeutung des Hardwarebits und sein
  Verhältnis zur tatsächlichen LRCK/MCLK sind noch nicht bestätigt.

Die Treiberadresse ist ein rekonstruierter lokaler
Peripherieregisterbereich, **keine Adresse eines externen I2C-DACs**.
Die konkrete DAC-Typbezeichnung folgt aus diesen Registerzugriffen
nicht. Die Clocksteuerung für den Audiobereich und deren erlaubte
Frequenzkombinationen erfordern weitere Analyse; ein Auslesen
einer Chip-ID durch diesen I2S-Pfad wurde nicht gefunden.

## Reproduktion

    python scripts/inspect_i2s.py analysis-output/mapped

i2s-device.json enthält die verifizierten Anker und rechnerisch
ermittelten Konfigurationswerte. i2s-code-excerpts.txt enthält den
relevanten statischen Disassemblerauszug.

## Vertiefte Registeranalyse

Siehe [I²S-Registerbelegung](i2s-register-bits.md) für die vollständige
Zuordnung aller neun vom Packer geschriebenen Register, die
Start-/Stop-/Cleanup-Bits und den zusätzlich rekonstruierten
Systemregisterblock. Die 96-kHz-Hardwarefähigkeit ist noch nicht bewiesen.
