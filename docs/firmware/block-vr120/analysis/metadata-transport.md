# Metadaten vom Music Assistant bis zum Block VR-120 (16.12.2026)

Reine Offline-Analyse der Originalfirmware FS2026-0500-0792.2.14.24.EX81323-1A9
und der lesend abgerufenen GitHub-Branch-Dateien von covela-saticon/musicassistant.
Keine Firmware-, Geräte- oder Music-Assistant-Änderungen. Kein Zugriff auf die
laufenden Installationen. Die Repository-Branch-Namen sind keine Bestätigung
des aktuell installierten Container-Images.

## 1. DIDL-Lite-Parser in der Firmware

CDS_DeserializeDidlToObjectEx (Log-Referenz b04d7c88) verarbeitet lokale XML-Namen
und prüft zusätzlich die Namespace-URI. GP = b068a378. Konkrete Belege:

| XML-Eigenschaft | Stringadresse | Namensvergleich | Weitere Verarbeitung |
|---|---|---|---|
| dc:title | b0b27a58 | b04d877c | DC-Namespace b04d87ac/b04d87b0, Stringpointer im Objekt +12 bei b04d87ec |
| dc:creator | b0b27a84 | b04d8814 | DC-Namespace b04d8844/b04d8848, Pointer +16 bei b04d8884 |
| upnp:album | b0b27ac4 | b04d8fc4 | UPnP-Namespace b04d8ff4/b04d8ff8, klassenabhängige Listen bei b04d9050 und b04d9094 |
| upnp:artist | b0b27acc | b04d90c0 | UPnP-Namespace b04d90f0/b04d90f4, Klassenmaskenprüfung b04d9128–34, Liste bei b04d9148 |
| upnp:albumArtURI | b0b27ad4 | b04d9174 | UPnP-Namespace b04d91a4/b04d91a8, Verarbeitung inkl. Attributen ab b04d91e0 |
| res@protocolInfo | b0b27978 | b04d82b4 | Ressourcendeskriptor +12 bei b04d82d4 |
| res@duration | b0b2799c | b04d83f0 | Parse b04d8408, Ressourcendeskriptor +40 b04d840c |

Artist und Album werden nicht unbedingt für alle Objektklassen gleich
verarbeitet. Die Klassenmasken müssen weiter aufgelöst werden, insbesondere
für audioBroadcast vs. musicTrack. Die Kenntnis des XML-Tags allein garantiert
noch keine sichtbare Anzeige. Der DMR-Getter b04e17c8 -> b049ad0c -> b047e868
liest eine aktuelle Track-Eigenschaftsliste (Auswahl +116/+120; Count +16;
zwei parallele Arrays +20/+24, 1-basierte Indizes). Siehe
[playback-deep-dive.md](playback-deep-dive.md) zu Selektoren, Display und FSAPI.

## 2. ICY-Streaming: neuer Nachweis

HTTP-Header-Literale icy-metadata:1 (b0b0d6ea) und icy-metaint (b0b0dcb4).
Das Vorhandensein des Request-Literals beweist noch nicht, dass DMR bei FLAC
den Header sendet. Der Response-Header wird in b0489a50–ac gesucht und sein
Integerwert bei HTTP-Streamzustand +136 abgelegt. b0489ad0–d4 setzt den Typ 0x24.
Der Datenparser b062f744 behandelt Typ 0x24 ab b062f76c. Er kennt StreamTitle=
(b0d2a350; xref b062fa0c–18) und StreamUrl= (b0d2a360; b062fa24–34).
b062f694–728 extrahiert den Wert inklusive Quote-/Semikolon-Behandlung.
b062fa80–a8 reichen Typ 1 (Titel) und Typ 0 (konvertierter Metadatenblock) an
b058b2a0 -> b046e414 (sbMetadataStoreItem). Dort werden Stream-ID und Typ
geprüft, vorhandene Werte verglichen und Änderungen signalisiert.
Bei Änderung sendet b062fae8–f4 Kategorie 0x35, Code 0x202
(b058b230 -> b0456b3c). Die genaue Zuordnung dieses Dispatch-Paars zum
folgenden Handler ist noch nicht durchgehend rekonstruiert.

pmsHandleSbEventRsfNewMetadata b049bd4c ruft b046e298 (Store-Lesezugriff),
sendet die Einträge an IAM (b049bdec -> b047f200 -> indirekter Slot +76)
und generiert explizit PMS_EVT_METADATA_UPDATED (33) in b049be10–18,
CALLR b0499eb8. Der DMR-Callback b04e2a94 reicht Event 33 NICHT an seine
Queue weiter; Weiterleitung von 23 = TRACK_INFO_UPDATED als Queue-Typ 11
ist nachgewiesen. Typ 11 -> b04e16e4 -> Callback 4 (von Zustand abhängig).
Ob alle beteiligten IAM-Modi auf dieselbe Weise reagieren, ist offen.
Aussage: Der ICY-Parser existiert, aber der untersuchte DMR-Metadatenweg
reagiert nicht einfach auf das PMS-Ereignis für laufende Metadaten.
Keine Folgerung, dass ICY in jeder Quelle oder jedem Audiocodec unterstützt
wird. StreamUrl ist keine gesicherte Cover-Schnittstelle im Block.

## 3. Native Spotify-Route und Next-URI

Native Spotify fragt SpGetMetadata (b051129c; z.B. b04ff09c) und danach
SpGetMetadataImageURL (b0511204; b04ff0c4) ab. Nach Erfolg folgt bei
b04ff0d4 ein indirekter Callback Code 12. Das ist eine eigene SDK-Route;
DLNA kann damit nicht durch gewöhnliche DIDL-Tags ihre Spotify-UI aktivieren.
Die Bildabfrage der Firmware ist quellspezifisch (DMR Selektor 8;
Spotify Selektor 5), siehe playback-deep-dive.

SetNext: DMR-Routine kopiert die zwei Strings aus Kontext+4820/+4824 in
eine Struktur +0/+4 (b04e2268–b04e22b0), loggt Added next URI and metadata
(b04e22e0–e8) und dispatcht b049ac44 bei b04e2320 mit 0x00820801/0x00820901.
Das ist eine tatsächliche Next-URI-/Metadatenübergabe und kein direkter
Setter des aktuellen Titels. Ein erfolgreiches SOAP-Ergebnis allein
bestätigt nicht den Wechsel des CurrentTrackURI. Die komplette
Transition-/Prefetch-Implementierung ist noch nicht aufgelöst.

## 4. Music Assistant: tatsächlich gelesener Quellcode

Repository: https://github.com/covela-saticon/musicassistant

### Default-Branch dev (nicht gleich Covela DEV-Build)

- helpers/upnp.py (Blob d00608bbef2aa28d6c0e9d8bd9d089bbadc9c5d2),
  L165–233: Dauerlos/RADIO/FLOW_STREAM -> Klasse audioBroadcast, nur title,
  albumArtURI, queueItemId, Beschreibung, Ressource; KEIN artist/album.
  Regulärer Track -> musicTrack, title/creator/album/artist/cover/duration.
- providers/dlna/player.py (0751c1ef77d96da9b4b218afe9db79a4c82ea40d),
  L419–459: Stop -> SetAVTransportURI -> Play; Next separat.
- controllers/player_queues.py (7e3e70fa18891598280d32948c1f56e9ca29ddd4),
  L1725–1768: PlayerMedia aus QueueItem wird mit Titel, Interpret, Album,
  Dauer und Cover-Proxy (500px JPEG via Streamserver) aufgebaut. L2064–2089:
  im Flow-Modus wird Queueing des nächsten Tracks übersprungen.
- controllers/streams/streams_controller.py
  (b3ce7d74f438a8d9c4d6004efd0f306a61349b85), L640–733:
  ICY nur wenn Icy-MetaData=1 angefordert und nicht deaktiviert. Alle
  16384 Bytes (full: 256000 Bytes) werden Titel aus dem aktuellen Queue-Item
  eingefügt, full zusätzlich Bildpfad als StreamURL. Der Plugin-Source-Handler
  L822–883 sendet hingegen keine ICY-Blöcke. RC: Code von dev, nicht unbedingt
  identisch mit aktuellen Covela-Branches.
- providers/universal_group/player.py (b3ada0d4d3dd7a741505b5eb65580c7ac6c09dc1),
  L275–291: Gruppenausgang setzt Flow-Medientyp und Gruppennamen als title;
  artist/album/image werden nicht weitergereicht.

### Individueller Branch covela-dev-gapless-source

Dieser Branch enthält bereits die Verbesserungen aus früheren Versuchen:

- helpers/upnp.py (52ebcdf09a4fb7969c2d855c82184041ff86c017), L164–253:
  include_stream_metadata erlaubt die Zusatzfelder auch bei audioBroadcast;
  live_track_id erzeugt musicTrack-DIDL mit optionaler Dauer, echtem Cover,
  Titel/Interpret/Album, ohne Content-Length zu behaupten. unicode_text
  erhält Umlaute statt numerischer Zeichenreferenzen.
- providers/dlna/player.py (0b197576c9033a17d0a6e57fdfc146585c181f8b),
  L357–436: löst URL und Metadatensnapshot auf, combine_artist, optionale
  GaplessAudioSource; alte Same-URI-Refresh-Experimente ausdrücklich
  deaktiviert (L408–410) wegen Renderer-Unterbrechungen.
  L821–877 enthält noch den experimentellen, nicht neu gestarteten
  Same-URI-Refresh. Daher nicht empfehlen, es als reine Metadatenaktualisierung
  erneut zu benutzen.
- helpers/playback_metadata.py (501fdd171363bb66b526f15ed862ffd91c8e4725),
  L19–50: Metadatensnapshot aus AudioSource-Session (oder Backend-Cache),
  Radio-StreamDetails oder bestehendem PlayerMedia, ohne Stream zu verändern.
- providers/universal_group/player.py (b53c45357240c02042c22960fe16b82604207b4e),
  L511–535, L571–594: Mitglieder erhalten initial bzw. beim Join Titel,
  Interpret, Album, Cover, Source/Session. Kein bloßer Gruppenname mehr.
- providers/spotify_connect/provider.py (c80368bc80ba1c65b8b81c7e0cf386adcf3d6c7e),
  L1199–1215, L1271–1282: normalisierte METADATA-Events setzen Track-URI,
  Titel, Artist, Album, Image-URL, Dauer, Position und Zeitstempel im
  StreamMetadata-Objekt; anschließend update_source_metadata.
- providers/dlna/gapless_source.py (a0645a0308b24f37bf110af64a35f80ecc79b2f2),
  L303–308, L343–445, L454–529, L555–705: neue URL pro Segment, DIDL musicTrack
  mit eigenem item_id, FLAC-Vorbis-Tags, vorzeitig SetNextAVTransportURI,
  anschließend EOF für das alte Segment; ein PCM-/Spotify-Quellgenerator
  bleibt erhalten. Der nächste Encoder wird gestartet und bereitgestellt,
  bevor die alte HTTP-Antwort endet. Kein Nachweis aus dieser Quelle allein
  für lückenloses oder bitgenaues Verhalten am echten VR-120.

### Stable-Vergleich (Branch-Stand, nicht installierte Version)

feature/covela-universal-stable und covela-universal-stable-dlna-stop:
helpers/upnp.py identischer Blob e4993a84e5758df2348a6eabb92161d02277f20b,
noch keine Zusatzfelder im audioBroadcast-Weg; UGP erstellt im jeweiligen
player.py einen Titel aus self.display_name ohne separate Metadaten.
Welche genaue Branch-/Commit-Version als Covela Stable auf dem Gerät
installiert ist, muss separat verifiziert werden.

## 5. Folgerung und Prüfplan (ohne Implementierung)

Das Hauptproblem der dynamischen Titelanzeige ist nicht zwangsläufig
ein fehlendes Feld, sondern eine fehlende Aktualisierung der vom DMR
verwendeten Track-Eigenschaften bei laufender URL. Das bereits vorhandene
Gapless-Experiment ist deshalb eine passende Hypothese: neue Track-URI
+ vollständiges DIDL + tatsächlicher EOF, ohne den Spotify-Quellstream
abzubrechen. Nicht erneut blind ICY auf FLAC erzwingen.

Nächster kontrollierter Test (nur auf Wunsch): Zwei kurze harmlose
FLAC-Streams mit gleicher Rate/Bitbreite, je eigenem URI, musicTrack-Klasse,
Titel/Artist/Album und lokal erreichbarem Cover. Jeweils getrennt
GetPositionInfo, GetMediaInfo, FSAPI info.name/text/artist/album/graphicuri,
GET des Folge-Streams und hörbaren Übergang erfassen (Current vs Next,
zeitlich relativ zu EOF). Vergleich ohne und mit echter EOF, sowie
audioBroadcast vs musicTrack bei gleichem Inhalt. Trackbeginn muss
mit tatsächlich gehörtem Audio übereinstimmen, nicht nur mit dem
früheren Backend-Metadatenereignis. Erst bei bestätigtem Übergang
auf Spotify-/UGP-Experimente übertragen. Keine Änderung der Stable-App.
