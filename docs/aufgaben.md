# Gemeinsame Aufgabenliste — Team ukat

## Aktuelle Umsteuerung — englischer Knowledge-Vertrag

Die frühere Priorität 2 ist gestoppt. Die begonnenen deutschen Werkzeuge
`zustaendigkeit_finden`, `antrag_vorbereiten`, `quellen_auflisten` werden
nicht weitergebaut und sind keine Merge-Freigabe für PR #3.
`leistungen_suchen` wird durch `search_knowledge` ersetzt.

| Reihenfolge | Aufgabe | Verantwortlich | Status | Abnahme / Abhängigkeit |
| --- | --- | --- | --- | --- |
| 1 | PR #1 merge-fertig halten | Markus + Codex | erledigt | Tests Python 3.12/3.14 grün; Merge durch Team separat |
| 2 | `knowledge/` als Bibliothek `sv-knowledge` in Backend einbinden; alle 13 Tools über MCP und REST unter englischen Vertragsnamen registrieren | Markus + Codex | in Arbeit | Samuel: Branch `feat/knowledge-tool-contracts`, Datei `knowledge/contracts/sv-lotse-tools.schema.json`. Branch jetzt verfügbar. Enthält bisher Import/Index und Schema; Tool-Laufzeit folgt laut Knowledge-Doku in Schritt 3. Zuständigkeit/Bibliotheksaufruf angefragt |
| 3 | Anonymes Abfrageprotokoll und Dashboard-Statistik auf neuen Vertrag umstellen | Markus + Codex | in Arbeit | Ausschließlich Toolname, festes Thema, Trefferzahl und technische UTC-Zeit; niemals Argumente von `prefill_form`, Formularwerte oder Originalfragen speichern |
| 4 | Testfragen-Runner gegen `search_knowledge` | Markus + Codex + Samuel | in Vorbereitung | `wissen/testfragen.yaml`, erwartete Zitate; Format mit Samuels Knowledge-Paket abstimmen |
| 5 | Azure `POST /api/v1/frage` | Markus + Codex | lokal erfolgreich getestet | Neue Kombination Account `aif-dvsv-dev-hackathon-01-we-01`: HTTP 200; Backend-Test mit belegtem Zitat aus ÖGK-Ratgeber PDF-Seite 31 und ehrlichem Unbekannt-Fall. Auf Knowledge-Suche umstellen, sobald Bibliothek vorliegt |
| 6 | Konfigurierbare Embeddings: Azure als Standard, Voyage als Rückfall | Samuel | zugewiesen | Bestandteil von `knowledge/`; kein paralleler Embedding-Code in Backend |

Samuels Vertrag ist maßgeblich für Namen, Eingaben, Ausgaben und Zitate.
Keine fehlenden Tools oder Schnittstellen erfinden. PR #3 bleibt Entwurf,
bis die Umsteuerung umgesetzt und geprüft ist.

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
| Samuel (Person 3) | Knowledge Base und Paket `sv-knowledge`: freigegebene Quellen-PDFs unter `wissen/quellen/`, Quellenqualität und fachliche Prüfung |
| Claude | Hosting, Deploy-Workflow und Connector-Anbindung; eigener Branch und eigener Worktree; keine Änderungen an `backend/` |

**Backend-Ausbau:** Branch `codex/backend-ausbau`, PR #3; noch nicht auf
`main`. Frühere Fachwerkzeuge werden durch den neuen Knowledge-Vertrag
ersetzt. Die Azure-Zitatprüfung berücksichtigt äußere Anführungszeichen
und PDF-Silbentrennungen zwischen Buchstaben; Zahlenbereiche werden nicht
zusammengezogen. Neue Regressionstests sichern diese Fälle ab.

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
| Azure-Assistent | Codex | lokal erfolgreich getestet | Neuer Zugang HTTP 200, belegte Antwort aus PDF-Seite 31; Konfiguration ausschließlich serverseitig. Integration mit `search_knowledge` folgt |
| Dashboard und Frontend | Person 2 | zugewiesen | API-Vertrag: `docs/frontend-api.md` |
| Knowledge Base / `sv-knowledge` | Samuel (Person 3) | zugewiesen | Werkzeugvertrag für 13 englische Tools, Zitatformat und konfigurierbare Embeddings; Branch-Veröffentlichung noch benötigt |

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
