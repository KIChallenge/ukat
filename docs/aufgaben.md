# Gemeinsame Aufgabenliste — Team ukat

## Prioritäten — Stand 14:30, 5. November 2026

| Reihenfolge | Aufgabe | Verantwortlich | Status | Abnahme |
| --- | --- | --- | --- | --- |
| 1 | PR #1 merge-fertig machen | Markus + Codex | erledigt | `main` integriert, sechs lokale Tests grün, Draft entfernt; Merge durch Team separat. Weitere Funktionen auf `codex/backend-ausbau` |
| 2 | `zustaendigkeit_finden`, `antrag_vorbereiten`, `quellen_auflisten` | Markus + Codex | erledigt (lokal) | Quellen je Fundstelle, unbekannte Datenstände explizit; Regressionen für unpassende Formulare und negierte Träger ergänzt; fachliche Prüfung durch Knowledge Base folgt |
| 3 | Anonymes Abfrageprotokoll und `GET /api/v1/statistik` | Markus + Codex | erledigt (lokal) | REST/MCP sowie Namen/SV-Nummern/Geburtstage im Test geprüft; Vertrag ergänzt. Nur feste Themen-Zusammenfassungen werden gespeichert |
| 4 | `wissen/testfragen.yaml` und Trefferquoten-Skript | Markus + Codex | erledigt (lokal) | Sechs Starterfragen: 6/6 Quellen-/Seiten-Treffer in Top 5. Kleiner Regressionstest, kein unabhängiger Qualitätsbenchmark |
| 5 | Azure: `POST /api/v1/frage` | Markus + Codex | Code umgesetzt; Live-Abnahme offen | Quellen-ID und Originalzitat serverseitig geprüft, ehrliches „weiß ich nicht“, gemeinsames Demo-Limit. Echter Azure-Test: HTTP 401 trotz neu eingetragenem Schlüssel; Zugang/Endpoint-Zuordnung noch zu klären |

**Betrieb:** Gepushte Änderungen am verfolgten Branch werden nach etwa zwei
Minuten auf `svagent.markusstoeger.com` live. Vor **jedem** Push die Tests
ausführen. Quellen-PDFs kommen nach `wissen/quellen/`; den automatischen
Import und den Deploy-Workflow betreut Claude. Nach dem Merge von PR #1
stellt Claude den Server auf `main` um. Hosting wird von Codex nicht verändert.

Vor jeder Aufgabe lesen. Vor Beginn den Status auf **in Arbeit** setzen;
nach Abschluss Ergebnis und verbleibende Einschränkungen eintragen.
Änderungen an gemeinsam genutzten Schnittstellen hier festhalten.

## Zuständigkeiten

| Verantwortlich | Bereich |
| --- | --- |
| Markus + Codex | `backend/`: Suche, Azure, Geschäftslogik, MCP-Werkzeuge und Dashboard-API; zugehörige Backend-Tests |
| Person 2 | Dashboard und Frontend |
| Person 3 | Knowledge Base: freigegebene Quellen-PDFs unter `wissen/quellen/`, Quellenqualität und fachliche Prüfung |
| Claude | Hosting, Deploy-Workflow und Connector-Anbindung; eigener Branch und eigener Worktree; keine Änderungen an `backend/` |

**Backend-Ausbau:** Branch `codex/backend-ausbau`; noch nicht auf `main`.
Vier Werkzeuge wurden zusätzlich über den echten MCP-SDK-Client gegen einen
separaten lokalen Uvicorn-Prozess mit 61 importierten Seiten geprüft.
Codeprüfung: keine verbleibenden blockierenden Befunde. Die komplette
Testsuite enthält 21 Tests, lokal unter Python 3.12 und 3.14 grün.
Vor dem Push wird sie erneut ausgeführt.

Claude konfiguriert das Backend über die Variablen aus `.env.example`,
insbesondere `SV_MCP_ALLOWED_HOSTS`. Erforderliche zusätzliche
Backend-Konfiguration zuerst hier als Abhängigkeit festhalten.
Für Azure: `AZURE_API_KEY`, `AZURE_OPENAI_BASE_URL`, `AZURE_OPENAI_MODEL`,
optional `AZURE_TIMEOUT_SECONDS` und `AZURE_MAX_REQUESTS_PER_MINUTE`.
Schlüssel ausschließlich als Server-Secret; keine Zugangsdaten in Git.
API-Verträge und Fehlerzustände für Person 2: `docs/frontend-api.md`.
Person 3 prüft die fachlichen Zuständigkeiten, Beilagen und Testfragen;
fehlende Belege bleiben ausdrücklich offen.

## Aufgaben und Status

| Aufgabe | Verantwortlich | Status | Ergebnis / nächster Schritt |
| --- | --- | --- | --- |
| Gemeinsame Suche über REST und MCP, PDF-Import | Codex | erledigt | Merge-fertiger PR #1 (CI Python 3.12/3.14 grün), Branch `codex/backend-start`; sechs Tests unter Python 3.12/3.14 geprüft |
| Backend lokal als Grundlage starten | Codex | erledigt | Port 8765; 61 PDF-Seiten lokal importiert; damaliger Basisstand ohne Modellaufrufe, keine privaten Fälle |
| Laufende Hosting-Arbeiten an Claude abgeben | Codex | erledigt | Eigene Tunnel beendet; nicht committete Hosting-Entwürfe samt Testentwurf unter `.local/hosting-handoff/` gesichert und aus dem aktiven Arbeitsstand genommen; Backend unverändert |
| Hosting, Deploy-Workflow und echte Connector-Anbindung | Claude | zugewiesen | Eigener Branch/Worktree; Backend über Umgebungsvariablen konfigurieren |
| Azure-Assistent | Codex | Code umgesetzt; Zugang offen | Siehe Priorität 5; Mock-Tests für Quellen, unbekannte Antworten, Budget und Fehlerfälle; echter Aufruf bisher HTTP 401 |
| Dashboard und Frontend | Person 2 | zugewiesen | API-Vertrag: `docs/frontend-api.md` |
| Knowledge Base | Person 3 | zugewiesen | Quellen unter `wissen/quellen/`; erwartete Quelle/Seite für Evaluationsfragen fachlich prüfen |

## Hosting-Erkenntnisse aus den bisherigen Versuchen

- Cloudflare Quick Tunnel: Aus dem aktuellen Netz keine erfolgreiche
  Verbindung zu TCP/UDP 7844. Der Versuch wurde beendet.
- Pinggy über SSH-Port 443: Verbindung erfolgreich; REST `/health` über
  die alternative Domain `.free.pinggy.net` erfolgreich mit HTTP 200 geprüft.
- Der erste MCP-Aufruf über Pinggy wurde vom Backend mit `421 Invalid Host
  header` abgelehnt. Der Tunnel kann `Host` auf `localhost:8765` setzen
  (`u:Host:localhost:8765`); diese Variante wurde noch nicht abschließend geprüft.
- Pinggy zeigt Browsern eine vorgeschaltete Seite. Der Header
  `X-Pinggy-No-Screen: 1` lieferte im Test JSON. Für Cross-Origin-Aufrufe
  benötigt dieser Header eine Backend-CORS-Freigabe; diese ist noch nicht umgesetzt.
- Pinggy Free endet nach 60 Minuten und vergibt beim Neustart neue URLs.
- Es gibt noch keine erfolgreich geprüfte ChatGPT-Installation des Connectors.
- Die lokalen Hosting-Entwürfe werden nur als ignorierte Übergabekopie in
  `.local/hosting-handoff/` aufbewahrt. Sie sind kein aktiver Hosting-Stand.
