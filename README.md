# SV-Lotse — Team ukat

KI-Challenge 2026, Use Case 1. Gemeinsames Backend für einen persönlichen
SV-Lotsen im Dashboard und als MCP-Connector.

**Umsteuerung in Arbeit:** Samuels Paket `sv-knowledge` soll die 13 Tools
unter englischen Vertragsnamen über MCP und REST bereitstellen.
Die bisherigen deutschen Fachwerkzeuge werden nicht weitergebaut.
Der Branch `feat/knowledge-tool-contracts` wird für die Integration benötigt;
aktuellen Status in [docs/aufgaben.md](docs/aufgaben.md) beachten.

**Bisheriger Entwurfsstand:** gemeinsame Suche und drei weitere MCP-Werkzeuge mit
Quellen, Antrags-Checkliste, anonyme Themenstatistik und ein Azure-Endpunkt
für belegte Originalzitate. Das Dashboard entwickelt Person 2; die fachliche
Knowledge Base betreut Person 3. Hosting und Connector-Anbindung liegen bei Claude.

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
- REST: `POST /api/v1/leistungen/suche`, `/api/v1/zustaendigkeit`, `/api/v1/antrag`
- Bestand: `GET /api/v1/quellen`; Dashboard-Statistik: `GET /api/v1/statistik`
- Azure: `POST /api/v1/frage` (serverseitige Konfiguration erforderlich)

Ein frischer Checkout hat bewusst eine leere Wissensbasis. Ohne Import
werden keine Treffer oder Leistungen vorgetäuscht. Für die Suche ist kein
API-Schlüssel nötig. Nur `/api/v1/frage` ruft bei Treffern und gültiger
Konfiguration Azure auf; die übrigen Funktionen laufen ohne Sprachmodell.

## Bereitgestellte Unterlagen importieren

Person 3 legt freigegebene Quellen-PDFs nach `wissen/quellen/`; den
automatischen Import im Betrieb betreut Claude. Für einen lokalen Test
können die PDFs auch unter `.local/sources/` liegen. Keine Zugänge oder Passwörter in das Repository übernehmen.

```bash
python -m backend.ingest '.local/sources/Antrag Kur und Reha.pdf' \
  --title 'Antrag auf Rehabilitation, Kur- bzw. Erholungsaufenthalt'
python -m backend.ingest '.local/sources/Serviceratgeber-2026_Broschuere_A5_OEAM_99-19_klein_korr.pdf' \
  --title 'ÖGK Serviceratgeber 2026'
```

Ein dokumentierter Quellenstand kann mit `--data-date 2026-01-01` mitgegeben
werden. Ohne diese Angabe bleibt `datenstand` unbekannt; das Importdatum
wird separat erfasst und ist kein Gültigkeitsdatum.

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
PDF-Seite (ab 1) und SHA-256 der Quelle. Zuständigkeiten werden nur als
explizit belegte Kontakte ausgegeben, keine individuelle Zuordnung geraten.
Antragsformulare benötigen einen fachlichen Treffer im Dokumenttitel;
fehlende Formulare, Unterlagen oder Stellen bleiben offen. Diese einfachen
Regeln sind konservativ und ersetzen die fachliche Prüfung durch Person 3.
Keine Quelle garantiert allein einen Leistungsanspruch.

## Retrieval auswerten

```bash
python -m backend.evaluate --fragen wissen/testfragen.yaml \
  --db .local/knowledge.sqlite --top-k 5 --min-quote 1.0
```

Der Bericht zählt nur Treffer mit richtiger Datei **und** PDF-Seite.
Exitcode 1 bedeutet: Zielquote verfehlt; ein fehlender/leerer Index ist ein
Fehler. Die sechs Starterfragen sind ein kleiner Regressionstest, kein
unabhängiger Qualitätsbenchmark. Person 3 ergänzt und prüft weitere Fragen.

## Azure und Protokoll

Nur serverseitig in `.env` bzw. im Secret Store setzen:
`AZURE_API_KEY`, `AZURE_OPENAI_BASE_URL` (HTTPS, Azure-Endpunkt mit
`/openai/v1`) und `AZURE_OPENAI_MODEL` (bereitgestellter Deployment-Name).
Die übrigen Optionen und Standardwerte stehen in `.env.example`.

`POST /api/v1/frage` ruft maximal fünf Fundstellen ab. Das Modell muss
Quellen-ID und wörtlichen Beleg liefern; das Backend prüft den Beleg gegen
den Originalauszug. Die ausgegebene Antwort besteht bewusst aus diesen
geprüften Zitaten, ohne freie Modell-Paraphrasen. Ohne Treffer oder bei
nicht belegbarer Ausgabe lautet sie „Das weiß ich nicht.“. Dokumenttexte
und Frage gelten als untrusted Daten, nicht als Systemanweisungen.

Standardmäßig gelten zehn KI-Aufrufe pro Minute je Backend-Prozess und
höchstens zwei gleichzeitig. Dieses gemeinsame Demo-Budget ist kein
Nutzerkontingent und keine Authentifizierung. Zugangsdaten gelangen nicht
in Antworten oder Anwendungsfehlermeldungen. Nur synthetische Situationen
eingeben: Die Frage wird an Azure übertragen; eine vorgeschaltete
Anonymisierung personenbezogener Eingaben ist nicht Bestandteil dieses Endpunkts.

Das lokale Abfrageprotokoll speichert ausschließlich feste Themenlabels,
daraus gebildete kurze Zusammenfassungen, Trefferzahlen und UTC-Zeit.
Originalfragen werden nicht gespeichert. `/api/v1/statistik` fasst
Nulltreffer als mögliche Wissenslücken zusammen. Kein Treffer ist ein
Retrieval-Signal; es beweist nicht, dass die Antwort in allen Quellen fehlt.

## Teamarbeit

- Backend: `backend/`, Python-Abhängigkeiten, Tests und Backend-Workflow.
- Frontend: eigener Bereich `frontend/`; konsumiert den dokumentierten API-Vertrag.
- Quellen/Qualität: passende offizielle Unterlagen und synthetische Beispielszenarien.
- Ein Branch pro Aufgabe, Änderungen per Pull Request in `main` integrieren.

Der [Frontend-Vertrag](docs/frontend-api.md) beschreibt Datenformat,
Ladezustände, leere Ergebnisse und Fehler. [Design](docs/backend-design.md)
und [Plan](docs/backend-plan.md) beschreiben die Basis; die
[aktuellen Prioritäten](docs/backend-prioritaeten-plan.md) den Ausbau.
Vor jeder Aufgabe [docs/aufgaben.md](docs/aufgaben.md) lesen und Status pflegen.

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
