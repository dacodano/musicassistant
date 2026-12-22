# Spotify Connect: Gerätefähigkeit, Freigabe und Zertifizierung (16.12.2026)

## Fragestellung

Ist eine neue Firmware mit 24-Bit-FLAC ausreichend, oder benötigt der
VR-120 eine neue Freigabe auf Spotify-Servern? Untersucht wurden das
Original-Updatepaket und die öffentlich dokumentierte offizielle SDK-API.
Es wurde keine Sitzung aufgebaut, keine Produktkennung ausgetauscht und
keine geschützte Information oder Musik abgefragt.

## 1. Direkter Firmwarebefund

Bei 0xb0ad1c68 steht ein JSON-Formatstring für die Spotify-ZeroConf-Antwort.
Die Anwendung referenziert ihn bei 0xb0462f30..0xb0462fc8
(GP 0xb068a378 + 0x440000 + 0x78f0).
Unter den 21 Schlüsseln befinden sich deviceID, deviceType, brandDisplayName,
modelDisplayName, libraryVersion, clientID, productID, accountReq,
availability und voiceSupport. In **diesem Template** fehlen die
heutigen Felder supported_capabilities und supported_drm_media_formats.
Die Existenz separater Identitätsfelder ist somit direkt nachgewiesen.
Es wurden nur Feldnamen, keine Laufzeitwerte, ausgegeben.

Ein alter Capability-Mechanismus existiert dennoch: Bei 0xb0e71de8 steht
Capabilities (Referenz 0xb051d5c4..0xb051d5d0).
Ein separater String bei 0xb0e732f8 benennt EsdkCapabilities als Nachricht;
die Funktion 0xb0525204 (Caller 0xb053d234) ruft eine Serialisierungsroutine
auf, meldet bei fehlerhafter Serialisierung einen zu kleinen Puffer und
ruft im Erfolgsfall eine weitere Routine auf. Die genaue Feldbedeutung
und serverseitige Behandlung sind bislang nicht entschlüsselt.

Die alte SDK-Initialisierung SpInit bestätigt unabhängig von der
Format-Tabelle aus der letzten Analyse eine lokale Qualitätsgrenze:
0xb0511e0c ruft 0xb0516d6c auf; 0xb0517710 liest das Konfigurationswort
bei Offset +124 und 0xb0517714 vergleicht es gegen 3. Werte darüber
führen zu einem Fehler. Die bekannte Auswahl sucht 96/160/320 kbit/s.
Der alte Client muss somit schon lokal erweitert/ersetzt werden, bevor
eine mögliche Serverentscheidung überhaupt isoliert geprüft werden kann.

Der case-insensitive Literal-Suchlauf in allen gemappten Bereichen ergab
keinen Treffer für supported_capabilities, supported_drm_media_formats,
kSpAudioQualityHifi24, FLAC_FLAC_24BIT oder hifi. Zwei Treffer für
lossless liegen bei 0xb0d2a867/0xb0d2a88d, außerhalb der identifizierten
Spotify-SDK-Stringgruppe, und sind kein Spotify-Lossless-Nachweis.
Das Fehlen eines Textstrings beweist nicht das Fehlen binärer Enum-
oder Capability-Felder.

## 2. Offizielle aktuelle SDK-API

Die dokumentierte Struktur SpZeroConfVars enthält separat die
Gerätekennung, Client-ID, Product-ID, eine Liste unterstützter
DRM-Medienformate und eine 64-Bit-Fähigkeitsmaske. Die Konfiguration
SpConfig enthält gesondert max_bitrate. Die Dokumentation veröffentlicht
eine eigene SpAudioQuality-Enum-Stufe kSpAudioQualityHifi24 und
die Media-Delivery-Formate kSpMediaFormatMp4Flac24Bit und
kSpMediaFormatFlacFlac24Bit. Das ist nicht dasselbe Enum wie
SpPlaybackBitrate; dessen aktuelle öffentliche Beschreibung enthält
Default, Low und Normal. Aus den Capability-Feldern lässt sich
deshalb kein gesichertes einzelnes Freischaltbit ableiten.

Spotify unterscheidet laut Initialisierungshinweisen die Client-ID
der Anwendung/Marke und die Product-ID der Produktmodelle.
Die technische Zertifizierung bezieht sich auf kommerzielle
Produktreihen. Laut offiziellen Update-Regeln erfordern reine
SDK-Updates zwischen Minor-Releases keine erneute Zertifizierung;
das Hinzufügen neuer Funktionalität soll dagegen Spotify vorgelegt
werden. Verlustfreies Audio ist eine relevante neue Funktion.
Diese Regeln belegen die Anforderungen einer offiziellen
Herstellerintegration, nicht den Aufbau einer Backend-Lossless-Whitelist.

Auch Spotify selbst erklärt, dass die Lossless-Einstellung pro
Connect-Gerät vorgenommen wird und kompatible Geräte aktuelle
Firmware benötigen.

## 3. Aussagekraft des Soloist-Vergleichs

Soloist ist ein offizieller Spotify-Client für Privatentwickler
auf unterstützten Linux-, macOS- und Windows-Systemen. Laut eigener
Dokumentation benötigt er beim Start einen persönlichen API-Key und
eine Connect-Sitzung; die Anleitung beschreibt die Verwendung des
Keys als Nachweis der Soloist-Berechtigung während des Logins.
Die öffentlich dokumentierte Unterstützung reicht bis 24 Bit/44,1 kHz.
Eine separate kommerzielle Zertifizierung jedes DIY-Lautsprechers
wird in dieser persönlichen Installationsanleitung nicht verlangt.

Music Assistant nutzt genau diesen offiziellen Client als Backend;
das Dokument unterscheidet Soloist (Lossless-fähig) von go-librespot
(320 kbit/s Vorbis) und kennzeichnet die tatsächliche Bitrate der
Soloist-Ausgabe als nicht direkt sichtbar. Die vorliegende erfolgreiche
MA-Wiedergabe ist daher ein plausibles Praxisindiz für diese Route,
aber das Pufferformat allein beweist keine tatsächlich bezogene
verlustfreie Quelle. Soloist ist kein META/MeOS-Binärprogramm und
sein persönlicher Zugang ist nicht ohne weiteres auf das alte SDK
übertragbar.

## 4. Ergebnis

| Frage | Befund |
| --- | --- |
| Hat der Block eine Produktkennung? | Ja, Feld nachgewiesen; Laufzeitwert nicht erhoben. |
| Meldet Spotify-Software Fähigkeiten? | Ja, modern dokumentiert und ältere Capability-Nachricht vorhanden. |
| Fehlt im Block die moderne Lossless-Implementierung? | Starke statische Evidenz: alte SDK-Version, lokale Quality-Grenze, fehlende moderne ZeroConf-Felder. |
| Muss jedes einzelne physische Gerät freigeschaltet werden? | Keine öffentliche Bestätigung. Soloist belegt einen alternativen legitimen Client-Zugang ohne individuelle Hardwareprodukt-Zertifizierung. |
| Muss der Hersteller die neue Funktion offiziell abstimmen? | Laut öffentlicher Hersteller-Update-Richtlinie ja. |
| Prüft Spotify für Lossless serverseitig auch Produkte/SDK-Versionen? | Möglich, aber die konkrete Logik und eine etwaige Whitelist sind nicht belegt. |

Der belegte erste Engpass ist der alte Spotify-Client, nicht eine
nachgewiesene Block-spezifische Sperre auf Spotify-Servern. Ein
offizielles SDK-Upgrade für die vorhandene Architektur und dessen
zulässige Integration wären Voraussetzung für einen aussagekräftigen
Test. Keine Änderungen oder Anfragen mit fremden Gerätekennungen;
kein Patch, keine Firmware-Aktualisierung am Verstärker.

## Quellen

- https://developer.spotify.com/business/documentation/commercial-hardware/implementation/reference/3.210
- https://developer.spotify.com/documentation/commercial-hardware/implementation/guides/initialization
- https://developer.spotify.com/partner/documentation/commercial-hardware/implementation/requirements/technical
- https://developer.spotify.com/business/documentation/commercial-hardware/launch/support
- https://support.spotify.com/al/article/lossless-audio-quality/
- https://developer.spotify.com/personal/documentation/soloist
- https://developer.spotify.com/personal/documentation/soloist/concepts/authentication
- https://developer.spotify.com/personal/documentation/soloist/tutorials/getting-started
- https://github.com/spotify/soloist/blob/main/README.md
- https://github.com/music-assistant/server/blob/dev/music_assistant/providers/spotify_connect/README.md

## Reproduktion

```sh
sha256sum -c SHA256SUMS
python scripts/inspect_spotify_capabilities.py analysis-output/mapped analysis-output/core.bin > /tmp/spotify-capabilities.json
cmp /tmp/spotify-capabilities.json analysis/spotify-capabilities.json
```
