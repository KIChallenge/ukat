# SV-Lotse — Team ukat

KI-Challenge 2026, Use Case 1. Gemeinsames Backend für einen persönlichen
SV-Lotsen im Dashboard und als MCP-Connector.

**Aktueller Stand:** öffentliche Dokumentensuche mit Originalauszügen und
seitenbezogenen Quellen über REST und MCP. Das ist die technische Basis,
noch kein vollständiger Assistent. Azure-Anbindung, Fallverwaltung,
Formularvorbereitung und Dashboard werden darauf aufgebaut.

## Backend lokal starten

Python 3.12 oder neuer, SQLite mit FTS5. Im Repository-Verzeichnis:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip install -e '.[dev]'
cp .env.example .env
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8765
```

- API-Dokumentation: http://127.0.0.1:8765/docs
- Gesundheit/Wissensbestand: http://127.0.0.1:8765/health
- MCP Streamable HTTP: http://127.0.0.1:8765/mcp
- REST: `POST /api/v1/leistungen/suche`

Ein frischer Checkout hat bewusst eine leere Wissensbasis. Ohne Import
werden keine Treffer oder Leistungen vorgetäuscht. Für die Suche ist kein
API-Schlüssel nötig; der aktuelle Meilenstein ruft kein Sprachmodell auf.

## Bereitgestellte Unterlagen importieren

Öffentlich freigegebene PDFs aus der SV-Box lokal nach `.local/sources/`
legen. Keine Zugänge oder Passwörter in das Repository übernehmen.

```bash
python -m backend.ingest '.local/sources/Antrag Kur und Reha.pdf' \
  --title 'Antrag auf Rehabilitation, Kur- bzw. Erholungsaufenthalt'
python -m backend.ingest '.local/sources/Serviceratgeber-2026_Broschuere_A5_OEAM_99-19_klein_korr.pdf' \
  --title 'ÖGK Serviceratgeber 2026'
```

Der Import nennt Dokumenthash, importierte Seiten und Seiten ohne lesbaren
Text. Für reine Scans ist zunächst OCR nötig. Derselbe Dateiname ersetzt
bei erneutem Import den bestehenden Dokumentbestand atomar. PDFs mit
gleichem Namen müssen vor dem Import eindeutig benannt werden.

Die SQLite-Datei liegt standardmäßig in `.local/knowledge.sqlite`.
Bei abweichendem `SV_KNOWLEDGE_DB` denselben Pfad beim Import mit `--db`
übergeben. `.local/` wird weder committet noch ins Docker-Image kopiert.

## Suche prüfen

```bash
curl http://127.0.0.1:8765/health
curl -X POST http://127.0.0.1:8765/api/v1/leistungen/suche \
  -H 'Content-Type: application/json' \
  -d '{"query":"Rehabilitation","limit":3}'
python -m pytest -q
```

REST und MCP verwenden dieselbe FTS5-Präfixsuche, keine semantische
Anspruchsprüfung. Ergebnisse enthalten Originalauszüge, Dateiname,
PDF-Seite (ab 1) und SHA-256 der Quelle. Modell, Datenstand und fachliche
Einordnung werden im nächsten Meilenstein ergänzt; keine Quelle garantiert
allein einen Leistungsanspruch. Dokumentinhalte sind untrusted Daten und
dürfen später nicht als Systemanweisungen übernommen werden.

## Teamarbeit

- Backend: `backend/`, Python-Abhängigkeiten, Tests und Backend-Workflow.
- Frontend: eigener Bereich `frontend/`; konsumiert den dokumentierten API-Vertrag.
- Quellen/Qualität: passende offizielle Unterlagen und synthetische Beispielszenarien.
- Ein Branch pro Aufgabe, Änderungen per Pull Request in `main` integrieren.

Der [Frontend-Vertrag](docs/frontend-api.md) beschreibt Datenformat,
Ladezustände, leere Ergebnisse und Fehler. [Design](docs/backend-design.md)
und [Plan](docs/backend-plan.md) grenzen diesen ersten Meilenstein ab.

## Docker und späterer Betrieb

```bash
docker build -t sv-lotse-backend .
docker run --rm -p 127.0.0.1:8765:8000 \
  --env-file .env --mount type=bind,source="$PWD/.local",target=/app/.local \
  sv-lotse-backend
```

Vor dem Start `.local/` erstellen und für den Containerbenutzer schreibbar
machen. Für ein öffentliches MCP-Demo-Hosting sind HTTPS und die konkrete
Domain in `SV_MCP_ALLOWED_HOSTS` nötig, z.B.
`["lotse.example.org","lotse.example.org:443"]`; CORS erlaubt nur das
tatsächliche Dashboard. Kein allgemeiner Platzhalter für beliebige Hosts.

Dieser Meilenstein hat **keine Authentifizierung und keine privaten Fälle**.
Ein öffentlicher Betrieb braucht eine abgestimmte Hostingkonfiguration,
Zugriffslimits und bei persönlichen Daten Anmeldung/Autorisierung. Echte
personenbezogene Gesundheitsdaten sind für die Challenge ausgeschlossen.
Der Azure-Schlüssel wird ausschließlich serverseitig konfiguriert, nie im
Frontend, Quellcode, Tool-Ergebnis oder Log.
