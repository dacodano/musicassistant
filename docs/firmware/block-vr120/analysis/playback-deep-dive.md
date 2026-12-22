# Playback- und Display-Analyse – 15.12.2026

Fortsetzung von [deep-dive.md](deep-dive.md) und [flac-deep-dive.md](flac-deep-dive.md).
Ausschließlich statische Analyse des originalen VR-120-Builds
FS2026-0500-0792.2.14.24.EX81323-1A9. Keine Gerätezugriffe oder Firmwareänderungen.
Adressen sind rekonstruierte Zieladressen; die Namen von Routinen sind Analystenbezeichnungen, außer bei ausdrücklich genannten Originalsymbolen/Literalen.

## 1. FSAPI: bestätigte Feldzuordnung

Zwei 28-Byte-Tabellen, beginnend bei 0xb071197c (Namensschema) und
0xb0ad9244 (Handler), verbinden die Node-IDs mit konkreten Codeadressen.
Die Getter lesen tatsächlich die folgenden Puffer (A1GbP = 0xb068a378).
Damit ist die in der früheren Analyse offene Feldzuordnung geschlossen:

| Node-Suffix | ID | Handler-Eintrag | Getter | Globaler Puffer |
|---|---|---|---|---|
| info.name | 0x10304010 | 0xb0ad927c | 0xb0469c24 | 0xb0ad8e50 |
| info.text | 0x10304020 | 0xb0ad9298 | 0xb046982c | 0xb0ad8e91 |
| info.artist | 0x10304040 | 0xb0ad92b4 | 0xb04697dc | 0xb0ad8f91 |
| info.album | 0x10304050 | 0xb0ad92d0 | 0xb046978c | 0xb0ad9091 |
| info.graphicuri | 0x10304060 | 0xb0ad92ec | 0xb04699fc | quellspezifische Abfrage |
| info.duration | 0x10304030 | 0xb0ad9324 | 0xb046987c | numerischer Wert |

Der Updater 0xb046a794 erhält in Reihenfolge vier Stringzeiger:
Name, Text, Interpret, Album. Er vergleicht jeweils bis 64/255/255/255
Bytes und kopiert bis 65/256/256/256 Bytes einschließlich Terminierung.
Name-, Interpret- und Albumänderungen lösen zusammen den name-Event aus;
Textänderungen separat den text-Event. Das Bild ist kein fünfter String in
diesem Updater. Der Name-Getter hat außerdem eine Sonderbehandlung für
einen lokalisierten Spotify-Hinweis (String-IDs 0x82 und 0x81).

Die Handler-Einträge besitzen für die sechs Info-Nodes oben bei +12
eine Null und bei +16 einen direkten Getter-Zeiger. Dagegen enthalten
play.control, play.rate und play.position bei +12 und +16 Codezeiger.
Das deutet sehr deutlich auf einen fehlenden Setter in diesen Info-Nodes
und passt zum früheren nicht erfolgreichen FSAPI-SET. Es beweist nicht,
dass keine andere interne Quelle die Felder ändern kann.

Das allgemeine Namensschema enthält zusätzlich description,
albumdescription, artistdescription, providername und providerlogouri.
Die Existenz der Namen allein beweist weder einen registrierten
Handler noch eine funktionierende Abfrage auf dem VR-120.

## 2. DLNA/DMR: getrennte Displayansichten

Die Routine 0xb043071c liest über 0xb04e17c8 drei quellspezifische
Eigenschaften: Selektor 1 = Name/Titel, 4 = Interpret, 5 = Album.
Sie kopiert den Titel zusätzlich in einen privaten DMR-Anzeigepuffer
bei 0xb06b9f5d (bis 0x400 Bytes), benutzt ohne vorhandenen Titel den
Fallback [Unknown], initialisiert den Textzeiger als leeren String und
ruft bei 0xb0430878 den gemeinsamen FSAPI-Updater auf. Die Interpret-
und Albumzeiger werden zusätzlich bei 0xb06bada0/0xb06bada4 abgelegt.

Das konkrete DMR-Displaydescriptor-Feld 0xb06ba394 verweist auf
0xb04304c8, das den privaten Titelpuffer für die UI benutzt.
Zwei weitere Einträge derselben Descriptorgruppe:

| Descriptor | Callback | Daten |
|---|---|---|
| 0xb06ba394 | 0xb04304c8 | Titelpuffer |
| 0xb06ba3c8 | 0xb04306a8 | Interpret, lokalisierter Labeltext |
| 0xb06ba3f0 | 0xb0430634 | Album, lokalisierter Labeltext |
| 0xb06ba418 | 0xb04305dc | weitere UI-Funktion, offen |

Die beiden Info-Callbacks benutzen dieselbe Formatzeichenfolge an
0xb06b9f34 (%s\n%s), getrennte 256-Byte-Zielpuffer und die Sprachlabels
0x1c1/0x1c0. In der deutschen Tabelle sind das Interpret: und Album:.
Die Sprachlookup- und -selektionsroutinen stehen bei 0xb044c278 und
0xb044c614; Deutsch ist Index 5, Englisch Index 0.

Diese Trennung erklärt die vom Nutzer beobachtete Darstellung:
Der DMR-Haupttitel kann korrekt sein, obwohl Interpret und Album erst
in der Info-Ansicht sichtbar sind. UNDOK kann die getrennten FSAPI-Felder
lesen. Der leere Text in genau dieser DMR-Route ist ausdrücklich im
Code angelegt. Genaue Pixelpositionen, Rotation der Infoseiten und
der vollständige Info-Tastendruckpfad sind noch nicht rekonstruiert.

Für Music Assistant ist eine kombinierte DIDL-Titelangabe daher ein
plausibler Weg, Interpret und Titel gleichzeitig in der Hauptansicht
zu zeigen. Die ursprünglichen separaten Felder können bestehen bleiben.
Die Grenzen der unterschiedlichen Titelpuffer und sichtbare Kürzung
müssen getrennt betrachtet werden. Es wurde nichts implementiert.

## 3. Warum der laufende Titelwechsel gesondert behandelt wird

Die PMS-Ereignistabelle bei 0xb0b124c0 nennt 38 Ereignisse. Zwei
unterschiedliche Ereignisse heißen PMS_EVT_TRACK_INFO_UPDATED (23) und
PMS_EVT_METADATA_UPDATED (33). Die DMR-Controller-Routine
0xb04e2a94 (dmrCtPmsCallback) übersetzt nur eine Teilmenge in ihre Queue:

| PMS-ID | Queue-Typ |
|---:|---:|
| 0 | 8 |
| 1 | 7 |
| 2 | 9 |
| 3 | 7 |
| 4 | 12 |
| 12 | 10 |
| 17 | 13 |
| 23 | 11 |
| 24 | 6 |
| 37 | 16 |

Der Fall 33 wird in genau diesem Callback nicht in die Queue
weitergereicht, während Fall 23 weitergeleitet wird. Die Ereignisse
10 (UNDERFLOWED) und 11 (RESUMED) haben hier ebenfalls keinen expliziten
Queue-Zweig. Das ist keine Aussage darüber, dass andere Firmwareteile
solche Ereignisse nicht verarbeiten.

Die DMR-Queue-Dispatchtabelle bei 0xb0b3347c hat 17 Einträge.
Für Typ 11 ist das 0xb04e16e4; dieser prüft den Controllerzustand
(+4808, Vergleich mit 5) und ruft außerhalb dieses Zustands indirekt
einen Callback mit Code 4 auf. Dieser Code gehört zur Controller-Ebene,
nicht einfach zur separaten DMR_EM-Ereignisnummerierung. Die weitere
Verbindung zwischen dieser unteren Queue und der oberen Eventebene
ist noch nicht vollständig aufgelöst.

Die separate obere DMR_EM-Tabelle (0xb0b31e3c) enthält unter anderem
MEDIA_TRANSITION (1), MEDIA_PLAYING (3), MEDIA_PAUSED (4) und
MEDIA_INFO (5). Die Routine dmrMtGenerateCallback bei 0xb04ddfc4
ruft eine registrierte Funktion auf. Bei 0xb041ccd8..0xb041ccf8 ist die
Anmeldung des App-Callbacks 0xb041baa4 zu sehen. Dieser addiert 0xf00
auf die Ereignisnummer und reicht sie an die App weiter. Der in der
DMR-UI registrierte Handler 0xb0430a5c verarbeitet 0xf05 (MEDIA_INFO)
und 0xf03 (MEDIA_PLAYING) so, dass der oben beschriebene Metadatensammler
0xb043071c erreicht wird. Damit ist der obere Event-to-UI-Pfad
statisch belegt.

Interpretation: Ein neuer Netzwerkstream bzw. eine neue Track-Information
ist aus Sicht des Players nicht zwangsläufig dasselbe wie die
Aktualisierung beliebiger Metadaten in einem kontinuierlichen Stream.
Das ist eine plausible Erklärung für den Unterschied zwischen
Einzeltiteln und dem Flow-Modus des Music Assistant. Welche PMS-Ereignisse
die jeweiligen realen Streamvarianten erzeugen und ob das allein die
beobachteten Probleme erklärt, bleibt offen.

## 4. Cover und Spotify-Quellpfad

Der Getter 0xb04699fc prüft die ausgewählte interne Playerklasse.
Für Klasse 2 benutzt er die DMR-Eigenschaftsroutine 0xb04e17c8 mit
Selektor 8, für Klasse 3 eine andere Routine, 0xb04fcac0, mit
Selektor 5. Die zweite hat eigene String-/Eigenschaftspuffer und liegt
im Spotify-nahen Bereich. Die vollständige Klassenzuordnung sowie
die Behandlung von Bilddownload, Cache und Displaydarstellung sind
noch offen. Eine verfügbare graphicuri bedeutet nicht automatisch
eine dargestellte Grafik; der Getterpfad ist von der vierteiligen
Textaktualisierung getrennt.

## Reproduzierbarkeit

    python scripts/extract_playback_tables.py analysis-output/mapped > analysis/playback-tables.json

Die JSON-Datei legt die Rohwörter beider FSAPI-Tabellen, die PMS- und
DMR_EM-Namen, alle Queue-Ziele, ausgewählte UI-Pointer und Sprachstrings
offen. Der Skriptaufruf überprüft wichtige Ankerwerte.
playback-code-excerpts.txt enthält den relevanten unveränderten
Disassembler-Auszug zu den Aussagen. Weitere Hilfsroutinen und
indirekte Aufrufe sind noch nicht vollständig rekonstruiert.
Keine Emulation, keine Laufzeitmessung, keine Änderungen an der Firmware,
Music Assistant oder dem Gerät.
