# Spotify-SDK-Speicher – ergänzender Offline-Befund

Vor der Metadatenanalyse wurden die Initialisierungsparameter in vier
Firmwareimages verglichen. Datenbasis und Hashes der Vergleichsimages
siehe [spotify-platform-comparison.md](spotify-platform-comparison.md).

Der alte SDK-Aufruf erhält bei VR-120 eine dedizierte Speicherregion von
genau 0x100000 Bytes (1 MiB). Das ist keinesfalls der gesamte physische
RAM und auch nicht zwingend der gesamte Speicherbedarf aller
Netzwerk-/Audiokomponenten. META-GP plus Offset liefert den Pointer;
b04fe79c speichert ihn in Kontext+76; b04febb4 übernimmt ihn in
Config+4, b04feb8c/b04feb9c setzen Config+8 auf 0x100000. Bei b04fecb4
wird die 0x98-Byte-Konfiguration kopiert; SpInit b04ff7b4 ruft intern
b0516d6c auf, das Pointer und Größe validiert; b0517820–2c initialisiert
den Allocator b051c66c.

| Image | SDK-Speicherbereich (Ende exklusiv) | Pointer-Store | Größenimmediate / Store |
|---|---|---|---|
| Block | b0bb45f0–b0cb45f0 | b04fe79c | b04feb8c / b04feb9c |
| Sonoro | b0ac8d28–b0bc8d28 | b0523ddc | b05241cc / b05241dc |
| Medion | b0f037a8–b10037a8 | b04a8070 | b04a8460 / b04a8470 |
| Teufel | b0ee1fe0–b0fe1fe0 | b04ac00c | b04ac3fc / b04ac40c |

In allen vier Fällen beginnt der folgende rekonstruierte Bereich exakt
am exklusiven Ende. Kein Überlappungsnachweis. Die höchsten rekonstruierten
App-Endadressen / Initialstacks sind Block b0fc7000/b0fe1000,
Sonoro b0e9a000/b0eb4000, Medion b1239000/b1253000, Teufel
b1202000/b121c000. Das deutet auf unterschiedliche Speicherauslegungen
hin (16/32 MiB plausibel), beweist aber keine physische RAM-Größe.
Die Werte sind virtuelle/rekonstruierte Adressen. Nicht aus dem
Updatepaket ableiten, dass eine SDK-Migration zwangsläufig am RAM scheitert.

Die alte SDK-Logik enthält eine dynamische Audio-Buffer-Berechnung,
u.a. b0526a64–b0526a9c und b0526b00–08; die Meldung über die
tatsächliche Buffergröße ist kein Offline-Beweis für eine feste
Laufzeitgröße. Buffer-/Allocator-Grenzen, sonstige RAM-Last und
neuer portierter SDK-Build müssten getrennt überprüft werden.

Dieser Zusatzbefund wurde vor dem Themenwechsel ermittelt. Es erfolgte
keine Modifikation und keine Messung der tatsächlichen RAM-Bestückung.
