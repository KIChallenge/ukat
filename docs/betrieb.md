# Betrieb: svagent.markusstoeger.com

Öffentliche Demo-Instanz des Backends für die KI-Challenge (Team ukat).

| Was | Adresse |
| --- | --- |
| MCP (Streamable HTTP) | `https://svagent.markusstoeger.com/mcp` |
| REST | `https://svagent.markusstoeger.com/api/v1/leistungen/suche` |
| Gesundheit | `https://svagent.markusstoeger.com/health` |
| API-Doku | `https://svagent.markusstoeger.com/docs` |

## Aktualisierung

Kein Deploy-Schlüssel im Repository. Ein systemd-Timer auf dem Server
holt alle 2 Minuten den eingestellten Branch von GitHub (öffentlich, HTTPS).
Bei neuem Stand: Abhängigkeiten aus `requirements.lock` installieren,
Dienst neu starten, `/health` prüfen. Schlägt die Prüfung fehl, geht der
Server automatisch auf den vorherigen Commit zurück.

Aktuell verfolgter Branch: `codex/backend-start`. Nach dem Merge von PR #1
auf `main` umstellen (Server: `/etc/svagent/branch`).

**Folge für alle:** Was auf diesen Branch gepusht wird, ist spätestens nach
zwei Minuten öffentlich live. Tests vor dem Push laufen lassen.

## Konfiguration

Umgebungsvariablen liegen nur auf dem Server, nicht im Repository:

- `SV_KNOWLEDGE_DB` = eigene SQLite-Datei außerhalb des Code-Verzeichnisses
- `SV_MCP_ALLOWED_HOSTS` = die Domain (mit und ohne `:443`) plus localhost
- `SV_CORS_ORIGINS` = `https://svagent.markusstoeger.com`; das Dashboard
  bekommt seine Herkunft hier eingetragen, sobald seine Adresse feststeht
- Azure-Zugang: wird serverseitig ergänzt, sobald das Backend ihn nutzt

Wissensbestand: die beiden PDFs aus `.local/sources/` (61 Seiten), auf dem
Server mit `python -m backend.ingest` importiert. Neue Quellen bitte an
Claude/Markus geben, sie werden dort ebenfalls importiert.

## Grenzen

Keine Anmeldung, keine privaten Daten, Rate-Limit 10 Anfragen/s je IP.
Nur für die Dauer der Challenge gedacht.

## Für das Team

### Dashboard (Frontend)

- Code in `frontend/` (z. B. Vite), eigener Branch, Pull Request.
- Lokal entwickeln gegen das **Live-Backend**:
  `https://svagent.markusstoeger.com` als API-Basis (bei Vite über
  `import.meta.env.VITE_API_BASE`). CORS erlaubt `http://localhost:5173`,
  `http://127.0.0.1:5173` und `http://localhost:3000`.
- Vertrag: `docs/frontend-api.md`, interaktiv unter `/docs`.
- Veröffentlichung automatisch: Liegt `frontend/package.json` auf dem
  verfolgten Branch, baut der Server `npm ci && npm run build` (mit
  `VITE_API_BASE` gesetzt) und liefert `dist/` (oder `build/`) unter
  `https://svagent.markusstoeger.com/` aus. Scheitert der Build, bleibt der
  alte Stand online. Relative Pfade zur API (`/api/...`) funktionieren dort
  ebenfalls, weil Dashboard und API dieselbe Domain haben.

### Wissensbasis (Quellen)

- Öffentlich freigegebene PDFs nach `wissen/quellen/` legen, Dateiname =
  Titel (z. B. `ÖGK Serviceratgeber 2026.pdf`), per Pull Request.
- Der Server importiert jede neue oder geänderte Datei automatisch
  (Merkmal: SHA-256). Kein Serverzugang nötig.
- Das Repository ist öffentlich: nur Dokumente, die ohnehin öffentlich
  erhältlich sind. Unterlagen mit unklarer Freigabe über Markus direkt
  auf den Server, nicht ins Repo.
