# Abtastraten: Firmwaregrenze oder Hardware? (15.12.2026)

Original VR-120 FS2026-0500-0792.2.14.24.EX81323-1A9, statische Analyse.
Siehe [FLAC-Analyse](flac-deep-dive.md) und sample-rate-code-excerpts.txt.

## Gesicherte Firmwarebefunde

- FLAC-Frame-Headerparser bei 0xb0115068 ff. besitzt ausdrückliche
  Fälle für 88.200 (0x15888), 96.000 (0x17700), 176.400 (0x2b110)
  und 192.000 (0x2ee00) Hz. Das zeigt, dass die Headerfelder verstanden
  werden, nicht dass das Gerät die zugehörigen Audiodaten in Echtzeit
  vollständig dekodieren oder physisch ausgeben kann.
- FLAC-Ausgabe-Callback (0xb0108798): bei 0xb01087ac..0xb01087b0 wird
  sample_rate - 6000 unsigned mit 42000 verglichen. Nur 6000 bis
  einschließlich 48000 Hz gelangen in den PCM-Pfad, andernfalls
  Rückgabewert 1. Höhere Abtastraten scheitern in diesem Wrapper
  unabhängig von der FLAC-Headerfähigkeit.
- Bittiefe: der Parser kennt 8, 12, 16, 20, 24 Bits ausdrücklich;
  die Ausgabe verarbeitet Samples in 32-Bit-Wörtern. Dies bedeutet
  kein natives 32-Bit-DAC-Signal und beweist keine effektive
  analoge Auflösung von 24 Bit.
- Resampler-Routine bei 0xb0102368 speichert ihre beiden
  Rateparameter im Kontext (+96/+100), skaliert sie und
  protokolliert bei 0xb01023e4 das an 0xb0146f40 vorliegende
  resamplerSetRatio()-Log mit Original- und angepassten Frequenzen.
  Die Initialisierung 0xb010240c übergibt 48000 als Zielparameter.
  Der Pfad bei 0xb010261c..0xb010263c übergibt für Eingangsrate
  unter 12000 Hz die Zielrate 24000 Hz, sonst 48000 Hz. Das ist
  ein zusätzlicher firmwareseitiger Beleg für feste Zielraten in
  diesem Resampler-Pfad. Ob alle Streamingquellen ihn durchlaufen
  und ob 44,1-kHz-Audio stets resampelt wird, ist noch offen.
- I2SRecvData-Pfad vergleicht bei 0xb0100d60 den Paketformatwert
  mit 32000 und reagiert auf einen daraus resultierenden
  booleschen Zustandswechsel. Die Hardware-Clockregister und
  die tatsächlich wirksame Taktrate sind noch nicht zugeordnet.

## Hardwarequellen

- Die Abgleichkennung FS2026-0500 passt zum Venice 6.5 (FS2026-5).
  Das FCC-Testdokument
  https://fcc.report/FCC-ID/YYX-HA-FS2026-F5/1813242.pdf
  nennt die HA-FS2026-05xxxx ETSI-Varianten und das Modul Venice 6.5.
  Dessen Hersteller-Produktbrief
  https://fccid.io/m/48838a37ce19233dbfe52640ae1bebcb5e95aff88cc3385e7b9b6dee0d59c3b5.pdf
  nennt den Chorus 3 FS1230 und analoge sowie I2S-/S/PDIF-Ausgänge,
  spezifiziert aber keine Maximal-Abtastrate dieser Schnittstellen.
- Der öffentlich abrufbare Produktleitfaden für das **andere Modul**
  Venice 8 FS2028 nennt auf S. 23 für I2S 48 kHz mit 16/18/20/24
  Bit und für S/PDIF 48 kHz / 24 Bit. Venice 8 basiert laut
  https://github.com/cweiske/frontier-silicon-firmwares ebenfalls
  auf FS1230. Das ist ein Indiz für ein gemeinsames Plattformdesign,
  kein Nachweis eines physikalischen Grenzwertes des FS2026-5.
  Quelle: https://usermanual.wiki/Frontier-Silicon/HA-FS2028-F-1407542.pdf
- Der VR-120-Hersteller nennt in seinem Datenblatt
  https://www.audioblock.de/media/eb/c7/04/1649073284/Datenblatt_VR_120_Block.pdf
  die unterstützten Dateiformate und Anschlüsse, aber keine
  DAC-Typbezeichnung oder maximale digitale Abtastrate. Unbekannt
  bleibt, ob der VR-120 das Streamingmodul analog oder digital
  an die nachgelagerte Audiostufe anbindet. Keine Messung am Gerät.

## Beurteilung

Die 48-kHz-Grenze im FLAC-Pfad ist eindeutig softwareseitig
implementiert. Weitere Teile des Audio-Subsystems arbeiten mit
programmierten 48-kHz-Zielraten; eine alleinige Änderung des
FLAC-Guards würde kein natives Hi-Res garantieren. Ein physikalisches
Maximum des Prozessors, seiner Clock-/I2S-Hardware oder des
tatsächlich verbauten DAC ist nicht nachgewiesen. Der nächste
statische Schritt ist die Zuordnung der Resampler-/I2S-Konfiguration
und hardwareseitigen Clock-Register, die Schaltplan-/DAC-Identifikation
bleibt eine separate Frage. Keine Patches, keine Tests am Gerät.

## Nachtrag: DAC-Kandidat Cirrus Logic CS4344

Der Herstellerbrief des Venice 6.5 nennt ausdrücklich einen DAC auf dem
Modul, aber keine Typbezeichnung:
https://neon-multimedia.hu/UserFiles/File/revo/venice-6_5.pdf

Ein technischer Test des Sangean WFT-3 mit Venice 6.5 identifiziert
(durch Auskunft, nicht als eindeutig lesbare Chipbeschriftung) den
Cirrus Logic CS4344 als Modul-DAC:
https://www.qobuz.com/fr-fr/magazine/story/Hi-Fi/Bancs-d-essai/Sangean-WFT-3-un-lecteur-reseau-a179585/

Auch für das verwandte Venice-6.2-Modul wurde in einem Forum eine
Herstellerantwort mit genau diesem DAC berichtet (Sekundärquelle):
https://www.stereonet.com/forums/topic/38646-dac-in-venice-62-module/

Cirrus Logic spezifiziert den CS4344 für 24 Bit, bis 192 kHz und
automatische Erkennung des Sample-/Master-Clock-Verhältnisses. Das
Bauteil hat keinen I2C-Konfigurationsport und unterscheidet sich von
CS4345/48 durch das serielle Audioformat. Datenblatt:
https://www.cirrus.com/products/cs4344-45-48

Im Firmware-Stringbestand ergab die Suche nach typischen DAC-Chipnamen
(CS43xx, PCM17xx, PCM51xx, WM87xx, AK44xx, ES90xx usw.) keinen
eindeutigen Treffer. Eine Typbezeichnung muss bei diesem DAC nicht im
Firmwarecode vorhanden sein. Das FCC-Archiv weist interne Fotos des
Venice-6.5-Moduls aus (Dokument 1813257); die Bilder des PDF konnten
nicht in lesbarer Form abgerufen werden.
https://fccid.io/YYX-HA-FS2026-F5/Internal-Photos/Venice-6-5-Internal-Photo-Exhibit-1813257

**Ergebnis:** CS4344 ist ein begründeter Kandidat für den Modul-DAC,
aber weder die konkrete Bestückung des VR-120 (inkl. Modulrevision)
noch dessen analoger/digitaler Routingpfad sind verifiziert. Falls
der CS4344 für Streaming tatsächlich verwendet wird, wäre der DAC
selbst nicht auf 48 kHz beschränkt. Das beweist keine Fähigkeit
der gesamten Kette, 192 kHz auszugeben.
