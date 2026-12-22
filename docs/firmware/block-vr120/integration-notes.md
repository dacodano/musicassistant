# Music Assistant: Einordnung und bestätigte Gerätetests

Ergänzung zur archivierten statischen Analyse, Stand 22.12.2026. Keine neue Firmware- oder Laufzeitanalyse, keine Softwareänderung. Die folgenden Live-Beobachtungen stammen aus früheren Tests mit dem Nutzer.

## Relevante Erkenntnisse

- [Metadaten-Transport](analysis/metadata-transport.md): DIDL-Lite unterstützt title, creator, artist, album, albumArtURI und res@duration. Objektklasse und Quellmodus beeinflussen die Verarbeitung.
- [Externe Metadaten](analysis/external-metadata-audit.md), [Content Browser](analysis/content-browser-metadata.md) und [DMR-Warteschlange](analysis/dmr-queue-external-update.md): sechs FSAPI-play.info-Felder sind Getter ohne nachgewiesenen Setter. Die interne Benachrichtigung TRACK_INFO_UPDATED existiert; RSF_NEW_METADATA und die verschiedenen Ereignisnummerndomänen dürfen nicht gleichgesetzt werden. Kein belegter externer DMR-Befehl für aktuelle Metadaten bei unverändertem HTTP-Stream.
- [Trackwechsel](analysis/track-transition.md): SetNextAVTransportURI stellt den nächsten Queue-Eintrag bereit. Das beweist weder einen aktuellen Metadaten-Setter noch einen bestimmten Vorpufferzeitpunkt.
- [Audio-Grenzen](analysis/sample-rate-limits.md), [I²S](analysis/i2s-driver.md), [Taktbaum](analysis/audio-clock-tree.md): FLAC-Ausgabe-Guard bis 48 kHz, feste Resampler-Zielraten; der DAC-Typ und eine physische Hardware-Obergrenze sind nicht belegt.
- [Spotify nativ](analysis/spotify-native-lossless.md), [Fähigkeiten](analysis/spotify-capabilities.md): alter Spotify-SDK-Pfad mit Qualitätsstufen bis 320 kbit/s nachgewiesen; keine belegte native Lossless-Unterstützung oder notwendige serverseitige Freigabe. Davon unabhängig ist Lossless über Music Assistant und DLNA möglich.

## LAN-Beobachtungen vom 16.12.2026

Auf dem VR-120 lief natives Spotify Connect. FSAPI GET lieferte FS_OK für Name, Artist, Album, Text, GraphicURI und Duration. Beispiel: getrennte Felder für einen Titel, Cover-URL und Dauer 237000 ms. Auch der Block-C lieferte entsprechende Felder; die Modelle sind nicht gleichzusetzen. Bei einer weiteren Messung wurde Name kombiniert aus Interpret und Titel ausgegeben und Duration war 0; die Quelle dieser zweiten Messung ist anhand des überlieferten Verlaufs nicht zweifelsfrei zuzuordnen. Mehrere Titelwechsel waren in den FSAPI-Gettern sichtbar. Das beweist nur die Lesbarkeit/Aktualisierung interner Metadaten, nicht externe Schreibbarkeit.

SSDP-Discovery über das Testskript lieferte keine passende Antwort, auch nach Abschalten von WireGuard; HTTP/FSAPI funktionierte. Ein breit angelegter Portscan verursachte laut Nutzer einen hörbaren Aussetzer. Keine Wiederholung nötig; fehlende SSDP-Antwort ist kein Nachweis fehlender DLNA-Unterstützung.

## Gapless und Stable

Nutzerbeobachtung: nahtlose Übergänge sind bereits bei deaktiviertem Flow-Modus möglich, auch ohne die experimentelle frühzeitige Spotify-Titelvorbereitung. Bei aktiviertem Flow-Modus ebenfalls nahtlos, möglicherweise leises Knacken. Ein zusätzlicher Nutzen des Vorbereitungs-Experiments ist nicht belegt. Historische DEV-Implementierung: Commit ff11112ff7bf2daa402f540cfd37947dc6becd56 im alten covela-saticon-Repository. Stable nicht für ein unbewiesenes Experiment verändern.

## Offene Frage: Fortschrittsbalken

Nutzerbeobachtung in Stable (Flow überall deaktiviert):
- Tidal einzeln am VR-120: Fortschrittsbalken vorhanden, bezieht sich bei Seek offenbar auf verbleibende Streamdauer.
- Tidal-Gruppe sowie Spotify Connect einzeln und in Gruppen: kein Fortschrittsbalken.

Hypothese, nicht nachgewiesene Ursache: Unterschied in DIDL res@duration, musicTrack vs. audioBroadcast, verfügbarer Dauer im PlayerMedia/StreamMetadata, tatsächlicher Streamlänge und FLAC STREAMINFO total samples. Die Firmware verarbeitet res@duration; eine genaue Zuordnung zur Anzeige in den genannten MA-Szenarien erfordert den Vergleich der tatsächlichen Übergabe. Kein erfundener Duration-Wert, keine erzwungene Streamunterbrechung.

## Arbeitsweise

Vor neuen Änderungen zuerst prüfen, ob der betreffende Befund schon in der aktuellen stabilen MA-Integration umgesetzt oder durch reale Tests bestätigt ist. Statische Indizien, Live-Beobachtung und Hypothese ausdrücklich trennen. Keine Änderungen an der Originalfirmware; keine Stable-Änderung ohne gesonderten Auftrag.
