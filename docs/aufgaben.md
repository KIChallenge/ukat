# Gemeinsame Aufgabenliste — Team ukat

## Prioritäten — Stand 14:30, 5. November 2026

| Reihenfolge | Aufgabe | Verantwortlich | Status | Abnahme |
| --- | --- | --- | --- | --- |
| 1 | PR #1 merge-fertig machen | Markus + Codex | in Arbeit | Aktuelles `main` integriert, Tests grün, PR aus Draft nehmen; Merge separat |
| 2 | `zustaendigkeit_finden`, `antrag_vorbereiten`, `quellen_auflisten` | Markus + Codex | offen | Quellen in jeder Ausgabe, verständliche Werkzeugbeschreibungen; keine personenbezogenen Formularfelder |
| 3 | Anonymes Abfrageprotokoll und `GET /api/v1/statistik` | Markus + Codex | offen | Thema, Trefferzahl und Zeit; keine Namen, SV-Nummern oder Geburtsdaten; Dashboard-Vertrag ergänzt |
| 4 | `wissen/testfragen.yaml` und Trefferquoten-Skript | Markus + Codex | offen | Erwartete Quelle/Seite je Frage; reproduzierbare Quote und sichtbare Wissenslücken |
| 5 | Azure: `POST /api/v1/frage` | Markus + Codex | offen | Quellenpflicht, ehrliches „weiß ich nicht“, Schlüssel nur serverseitig |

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

Claude konfiguriert das Backend über die Variablen aus `.env.example`,
insbesondere `SV_MCP_ALLOWED_HOSTS`. Erforderliche zusätzliche
Backend-Konfiguration zuerst hier als Abhängigkeit festhalten.

## Aufgaben und Status

| Aufgabe | Verantwortlich | Status | Ergebnis / nächster Schritt |
| --- | --- | --- | --- |
| Gemeinsame Suche über REST und MCP, PDF-Import | Codex | erledigt | Draft-PR #1, Branch `codex/backend-start`; sechs Tests unter Python 3.12/3.14 geprüft |
| Backend lokal als Grundlage starten | Codex | erledigt | Port 8765; 61 PDF-Seiten lokal importiert; keine Modellaufrufe und keine privaten Fälle |
| Laufende Hosting-Arbeiten an Claude abgeben | Codex | erledigt | Eigene Tunnel beendet; nicht committete Hosting-Entwürfe samt Testentwurf unter `.local/hosting-handoff/` gesichert und aus dem aktiven Arbeitsstand genommen; Backend unverändert |
| Hosting, Deploy-Workflow und echte Connector-Anbindung | Claude | zugewiesen | Eigener Branch/Worktree; Backend über Umgebungsvariablen konfigurieren |
| Azure-Assistent, nächste Backend-Ausbaustufe | Codex | offen | Nach Prioritäten 1–4, siehe Stand 14:30 |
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
