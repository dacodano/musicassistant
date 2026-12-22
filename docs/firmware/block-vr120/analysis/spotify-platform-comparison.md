# Spotify-Schnittstellen und Plattformvergleich (16.12.2026)

Ausschließlich statische Offline-Analyse zu den Fragen, wie das alte
Spotify-SDK an die Anwendung gekoppelt ist und ob neuere SDKs für
dieselbe Modulfamilie existieren. Keine Änderung der Firmware, kein Flashen,
keine Verbindung zu Spotify und keine Live-Tests.

## 1. SDK-Grenze im Block

In [spotify-interface-map.tsv](spotify-interface-map.tsv) wurden 34
benannte Wrapper anhand von String-Referenzen und direkten Kontrollfluss-
Referenzen zugeordnet. Zu 32 wurden direkte Aufrufe auf Anwendungsseite
gefunden; die Liste ist kein vollständiger Symbol- oder Linker-Export.
Alle Adressen sind gemappte META-Adressen.

- Kommandodispatcher 0xb04ff6a0 liest bei 0xb04ff710 eine Befehls-ID,
  begrenzt sie auf 28 und verwendet bei 0xb04ff734..0xb04ff7a4 eine
  Tabelle mit 29 Fällen. Die Wrapper-Aufrufe umfassen Play, Pause, Seek,
  Position, Shuffle, Repeat, Volume, Anmeldung und Qualitätsstufe.
  Nicht alle Aufrufe laufen über diesen Dispatcher.
- Initialisierung erfolgt über SpInit, Freigabe über SpFree. Der
  Anwendungsaufruf SpPumpEvents bei 0xb04fff04 liegt im nachfolgenden
  Ereignisverarbeitungspfad.
- Der Ereignis-Callback 0xb04fef74 behandelt Ereignisse 0..16 mit
  Sprungtabelle 0xb04fefb8..0xb04ff00c. Beispiel: getrennte Abfragen
  von Metadaten und Bild-URL bei 0xb04ff09c und 0xb04ff0c4, danach
  Weitergabe an indirekten Anwendungs-Callback bei 0xb04ff0dc.
- Der Volume-Callback 0xb04fc710..0xb04fc774 maskiert den Wert auf
  16 Bit, verarbeitet Zustandsbedingungen, speichert ihn bei
  Kontextoffset +56 und meldet das Ereignis 16 an die Anwendung.
  Das ist nicht der analoge Verstärker-Lautstärkeregler selbst.

### Registrierte Callback-Tabellen

Die Initialisierung bei 0xb04feae0..0xb04feafc nullt zwei
Stack-Strukturen mit 20 bzw. 12 Byte. Die beobachteten Einträge:

| Struktur | Offset | Anwendungspointer | Befund |
| --- | --- | --- | --- |
| Connection | 0 | 0xb04fe0ec | on_notify |
| Connection | 4 | 0xb04fda64 | on_new_credentials |
| Connection | 8 | NULL | on_message nicht registriert |
| Playback | 0 | 0xb04fef74 | Ereignisse |
| Playback | 4 | 0xb04fff20 | PCM-Audio |
| Playback | 8 | NULL | SDK-interne Seek-Brücke |
| Playback | 12 | 0xb04fc710 | Lautstärke |
| Playback | 16 | 0xb04fd9b4 | Presets |

Connection-Aufbau bei 0xb04fecc0..0xb04fecec; SDK-Funktion
0xb050617c referenziert die drei Connection-Callback-Namen und kopiert
drei Pointer nach 0xb0e7cc48. Playback-Aufbau bei
0xb04fecf4..0xb04fed38; SDK-Funktion 0xb05062bc prüft die Pflichtcallbacks
und kopiert fünf Pointer nach 0xb0e7cc30. Details des PCM-Paketwegs siehe
[spotify-native-lossless.md](spotify-native-lossless.md).

Die alte Anwendung koppelt sich also an eine klar erkennbare logische
SDK-Schnittstelle. Das beweist keine separat austauschbare dynamische
Bibliothek. Ein eigenständiges SDK-Objekt, eine vollständige ABI und
Plattform-/Netzwerkdienste sind nicht vollständig rekonstruiert.

## 2. Vergleichs-Firmware

Quellarchiv: https://github.com/cweiske/frontier-silicon-firmwares
(Öffentliches Drittarchiv, keine Hersteller-Signaturprüfung).
146 Einträge unter FS2026-0500 wurden nach Dateinamen untersucht.
Das höchste dort gefundene Release ist 2.14.35c.EX87066; dies ist
kein Beleg für den weltweiten letzten Hersteller-Build.
FS2028-0000 hat eine abweichende Versionslinie und wurde nicht
auf SDK-Ebene untersucht. Die drei folgenden FS2026-0500-Samples
haben ISU-Magic 0x1176, 124-Byte-Header, Formatversion 1, gültige
Payload-MD5 und einen mittels LZO entpackbaren Kern. Jeweils stimmen
der Git-Blob-Hash mit dem Archiv, die entpackte Länge mit der
deklarierten Größe und zwei SDK-Versionsstrings miteinander überein.

| Gerät | Firmware | Spotify SDK | Core-Dateioffsets für Version | on_audio_data |
| --- | --- | --- | --- | --- |
| VR-120 (Original) | 2.14.24.EX81323 | 3.103.26 | siehe spotify-native-lossless.md (gemappte Adresse) | vorhanden |
| Sonoro STREAM SO-410 | 2.14.35c.EX87066 | HEAD-v3.166.69-g24821f73 | 0x344308, 0x3451d4 | 0x3434c0 |
| Medion P85289 (MD88289) | 2.14.35c.EX87066 | HEAD-v3.166.69-g24821f73 | 0x3b72f0, 0x3b81bc | 0x3b64a8 |
| Teufel Radio 3sixty (ältere Generation) | 2.14.34c.EX85836 | HEAD-v3.156.25-g68d18d29 | 0x387c64, 0x388f30 | 0x386e1c |

Modulfamilie FS2026-0500 / FS1230 / Venice 6.5 (Chorus 3) laut
öffentlicher Plattformzuordnung. Eine identische Platine, identischer
RAM/Flash-Ausbau oder identische Peripherie zwischen den Produkten
ist daraus nicht abzuleiten.

### Fingerabdrücke

| Archivpfad | Bytes | Git-Blob-SHA1 | SHA256 |
| --- | ---: | --- | --- |
| FS2026-0500/ir-mmi-FS2026-0500-0659.2.14.35c.EX87066-1B1.isu.bin | 3365429 | 82caa39ba86e8fc02272824e1c64bff0c75d29b9 | 5830082b9b8b17c2f83e9b5820f7757f5f40c626b949366a8ef9b3d5fa35ed61 |
| FS2026-0500/ir-mmi-FS2026-0500-0805_V2.14.35c.EX87066-1A14.isu.bin | 3545653 | 0d6cf423cde9ae1a4d6be730414e3278b29cbaa1 | 803446923944aba0fc37a69e44f8a60eaa04793786bd79f412a29a76537fc4aa |
| FS2026-0500/ir-mmi-FS2026-0500-0783_V2.14.34c.EX85836-1A25.isu.bin | 3545653 | 945d87a6f0d79380e23e358b3fc0791521fa8327 | 305c4a6cf7a4573cdb80fa935405be1ce6e21af11e15567f9196338868ecc94e |
| FS2340-0000/ir-cui-FS2340-0000-0415_V4.10.20.1bbe09-1A28.isu.bin | 4726170 | b39bf4876db6673f064c407d5275110c4058b53a | b0d40d4572c73863bb3d35bcea9126d606cb005d41d780934fe8dbe958893bbb |

| Kern | Bytes | SHA256 |
| --- | ---: | --- |
| Sonoro | 5761588 | df03594bad8cf6ce34734cae412100bad57648de008d21f8c857d75b4b3ed154 |
| Medion | 6233780 | 3e642bb4193eb67a73bb536d9a9cd9f8fe71e12be19f8f301a20d70d29e5d33a |
| Teufel | 6042132 | 51928391421e722d4df5746fa5753ed00dd62b2ac6d68ae94ef059fb5da6c295 |

Zusätzliche Hersteller-Firmwaredateien und ihre extrahierten Kerne
liegen im temporären, gitignorierten work/comparison-Bereich; sie
werden nicht im Projektarchiv dupliziert. Archivpfade und Hashes
erlauben die spätere erneute Beschaffung und Prüfung.

## 3. Neuere Plattform als Referenz, nicht als Ersatz

Ruark R1S verwendet Venice X (FS2340 / FS1440 / Chorus 4 laut
Plattformzuordnung); Ruark bestätigt Spotify Lossless für den R1S.
Das untersuchte Drittarchiv-Paket (4.10.20) hat denselben ISU-
Außenheader und gültige Payload-MD5, aber einen anderen internen
Aufbau. Die alten CompSize/DecompSize-, FSH1- und LZO-Marker fehlen.
Hohe Entropie (ca. 7,94 bit/Byte in Bereichen ab 64 KiB) unterscheidet
Kompression nicht zuverlässig von Verschlüsselung. Kein Kern oder
SDK wurde daraus verifiziert; somit auch keine Lossless-Fähigkeit
genau dieser archivierten Firmware-Version nachgewiesen.
Roberts Rambler Max (FS2340) nennt in seiner Anleitung SDK 3.200.445.
Dies ist ein Hinweis auf die Nutzung der neueren Media-Delivery-API
auf Venice X; 3.200.445 liegt aber noch vor dem 24-Bit-FLAC-Release.

## 4. Konsequenz aus der SDK-Historie

- 3.166.69 ist laut offiziellem Spotify-Changelog die letzte Version
  mit direkter PCM-Übergabe; danach Media Delivery.
- 3.204.105 fügt die Anfrage und den Empfang von 24-Bit-FLAC hinzu.
- Die heutige Media-Delivery-API nutzt separate Start-, Daten-, Ende-,
  Positions-, Seek- und Flush-Callbacks sowie Streamzustandsmeldungen.
  Eine moderne offizielle Integration muss daher Decoder, Puffer und
  Positions-/Seek-Semantik an diese API anbinden. Der gemeinsame
  32-Bit-PCM-Pfad des Blocks ist ein Kandidat für die Ausgabe;
  weder ABI-Kompatibilität noch Ressourcenbudget sind belegt.
- Spotify nennt in der FAQ die Aktivierung neuer Audioformate für
  Entwicklerkonten und eine Media-Delivery-Zertifizierung pro
  Plattform. Das ist keine Bestätigung einer individuellen
  Freischaltliste pro Verstärker.
- Keine untersuchte FS2026-0500-Firmware belegt ein SDK ab 3.204.105.
  Der nächste Erkenntnisschritt wäre zu klären, ob ein offiziell
  verfügbares SDK dieser Generation für FS1230/META/MeOS existiert,
  einschließlich RAM-Budget und Interface-Kompatibilität. Venice X
  ist wegen der unterschiedlichen Hardwareplattform kein geprüfter
  Ersatz. Auch Sonoros Ausschluss älterer Modelle aus seiner
  Lossless-Kompatibilitätsliste ist kein Beweis einer absoluten
  physikalischen Grenze des FS1230.

## Quellen

- https://github.com/cweiske/frontier-silicon-firmwares/tree/master/FS2026-0500
- https://github.com/cweiske/frontier-silicon-firmwares/tree/master/FS2340-0000
- https://developer.spotify.com/partner/documentation/commercial-hardware/implementation/changelog
- https://developer.spotify.com/partner/documentation/commercial-hardware/
- https://github.com/MatrixEditor/fsapi-tools
- [Bisherige Analyse der Gerätefähigkeiten und Zertifizierung](spotify-capabilities.md)
