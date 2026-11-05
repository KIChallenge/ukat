# Backend-Prioritäten — Umsetzung vom 5. November 2026

> Umsteuerung: Punkt 2 dieses ursprünglichen Plans ist gestoppt.
> Maßgeblich ist jetzt `docs/aufgaben.md`: Samuels Bibliothek `sv-knowledge`
> mit 13 englischen Werkzeugen, `search_knowledge` statt deutscher Suche.
> Der Vertrag ist jetzt verfügbar; keine parallelen Fachwerkzeuge weiterbauen.

Grundlage: Markus' freigegebene Prioritäten, Stand 14:30.

1. PR #1 mit aktuellem `main` prüfen, Aufgabenliste aktualisieren, Tests
   vor dem Push, Draft-Status entfernen. Kein automatischer Merge und keine
   Änderung an Claudes Hosting-/Deploy-Konfiguration.
2. Belegte Werkzeuge aus derselben Wissensbasis für REST und MCP aufbauen.
   Zuständigkeiten sind belegte Kandidaten, keine erfundenen Anspruchszusagen.
   Antrag-Vorbereitung liefert Formular, Unterlagen und zuständige Stelle
   als zitierte Checkliste ohne personenbezogene Felder. Wo Belege fehlen,
   bleiben die Angaben offen. Quellenbestand nennt echten Dokumentstand,
   falls erfasst, und separat den Importzeitpunkt.
3. Protokoll speichert ausschließlich vordefinierte Themen und daraus
   gebildete kurze Fragezusammenfassungen, Trefferzahl und UTC-Zeit.
   Freitext, Namen, Geburtsdaten, SV-Nummern, IPs und Nutzerkennungen werden
   nicht in dieser Statistik gespeichert. SQLite-Statistik wird über
   `GET /api/v1/statistik` für das Dashboard bereitgestellt.
4. YAML-Testfragen gegen echten Index auswerten: erwartete Datei und
   PDF-Seite müssen in den Top-k-Treffern vorkommen. Fehlender Index ist
   ein sichtbarer Fehler, keine gute Quote. Tests bleiben ohne Netz lauffähig.
5. Azure-Aufruf nur mit serverseitig konfiguriertem Schlüssel. Antwort
   verwendet ausschließlich abgerufene Quellen; unbekannte Quellen-IDs
   oder Zitate ohne Beleg werden verworfen. Veröffentlicht werden ausschließlich
   geprüfte Originalzitate statt freier Modell-Paraphrasen. Ohne Treffer keine Modellanfrage
   und ehrliches „weiß ich nicht“. Timeout/Fehlkonfiguration liefern
   verständliche Fehler ohne Zugangsdaten.

Dateien: `backend/tools.py`, `backend/privacy.py`, `backend/telemetry.py`,
`backend/assistant.py`, `backend/evaluate.py`; Erweiterung von
`backend/knowledge.py`, `backend/models.py`, `backend/main.py` und
`backend/ingest.py`. Zugehörige Tests unter `tests/`; Verträge in
`docs/frontend-api.md`, `docs/openapi.json` und `.env.example`.
Testfragen unter `wissen/testfragen.yaml`; keine fremden Quellen-PDFs ändern.

Für jedes Verhalten zuerst einen fehlschlagenden Test schreiben, dann
implementieren und den vollständigen Backend-Testlauf ausführen.
Vor jedem neuen Arbeitsschritt `docs/aufgaben.md` lesen und Status pflegen.
Vor jedem Push Tests, Git-Diff und Geheimnisse prüfen. Öffentliche
Erreichbarkeit allein belegt keine sichere Freigabe kostenpflichtiger APIs.
