# SV-Lotse — Team ukat

KI-Challenge 2026, Use Case 1. Das Backend verbindet Samuels Knowledge Base
mit einem Dashboard und MCP-Clients. Die Fachfunktionen orientieren über
Leistungen, Quellen und Anträge; sie stellen keine Diagnosen und treffen
keine verbindlichen Anspruchsentscheidungen.

Aktive Entwicklung ausschließlich im **privaten** Repository
`Samuelk0nrad/sv-ki-challenge`. Keine weiteren Pushs ins öffentliche
`KIChallenge/ukat`; die spätere Abgabe wird separat vorbereitet. Quellen,
Indizes und Zugangsdaten gehören auch nicht ins private Repository.

## Start

Python 3.12+, SQLite/FTS5. Beide lokalen Pakete explizit installieren:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip install --no-deps -e ./knowledge -e .
cp .env.example .env
mkdir -p .local/index
```

Pfade/Schlüssel in `.env` konfigurieren. `.env` wird für Backend und
Knowledge-Paket gelesen; exportierte Variablen haben Vorrang. Vollständige
UC1-Quelldaten außerhalb von Git nach `SV_DATA_DIR` legen. Samuels Paket
verlangt die vorgegebenen Ordner, insbesondere `Rechtstexte`,
`Medikamenten Erstattungskodex`, `Leistungskataloge`, `Anträge und Formulare`.
Siehe [Knowledge-Dokumentation](knowledge/README.md).

```bash
set -a
source .env
set +a
sv-knowledge build
sv-knowledge index --dense off
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8765
```

`--dense off` nutzt Sparse-Suche ohne Embedding-Key; `--dense auto` nutzt bei
konfiguriertem Voyage-Key zusätzliche Vektoren. Die abgestimmte Aufteilung nutzt Voyage für Embeddings und Azure für das
Sprachmodell; ein zweiter Embedding-Anbieter ist nicht geplant. Der Index muss zum SQLite-Build passen.
Embedded Qdrant erlaubt genau **einen Prozess** pro Verzeichnis. Den Index
nie parallel zum laufenden Backend am selben Pfad aufbauen.

Ein frischer Checkout hat keine echte Wissensbasis. `/health` zeigt fehlende
Laufzeit/Indexbereitschaft; das Backend liefert keine erfundenen Treffer.
Die alten zwei PDF-Importe allein ersetzen nicht Samuels vollständigen Build.

## Schnittstellen

- MCP Streamable HTTP: `/mcp`, alle 14 englischen Vertragsnamen.
- Werkzeug-Inventar: `GET /api/v1/tools`, mit `privacy` und `available`.
- REST: `POST /api/v1/tools/{name}`; derselbe Vertrag und Dispatcher wie MCP.
- Quellenbelegte Azure-Antwort: `POST /api/v1/frage`.
- Anonyme Themenstatistik: `GET /api/v1/statistik`.
- Private API: Upload `/api/v1/documents`, PDF `/api/v1/drafts/{ref}/pdf`,
  Löschung `DELETE /api/v1/session`.
- Interaktive API-Dokumentation: `/docs`.

[Frontend-Vertrag](docs/frontend-api.md) und
[Werkzeugschema](knowledge/contracts/sv-lotse-tools.schema.json) beschreiben
Eingaben, Antworten, Belege, Fehler und Nutzerzustände. Belege verwenden
`citation` und `read`; keine Download-Links aus Dateinamen erfinden.
Noch nicht implementierte Bibliotheksfunktionen sind sichtbar nicht verfügbar.

Der alte REST-Suchpfad `/api/v1/leistungen/suche` bleibt vorübergehend für
das bisherige Dashboard erhalten. Er durchsucht nur die alte PDF-Datenbank
`SV_KNOWLEDGE_DB`; neue Gesetze/EKO liegen im anderen Schema `SV_DB_PATH`.
Es gibt keine alten deutschen MCP-Tools mehr.

## Datenschutz und KI-Grenzen

Nur synthetische oder bereitgestellte anonymisierte Challenge-Beispiele
verwenden. Die private API bleibt ohne `SV_PRIVATE_TOOL_TOKEN` gesperrt.
Ein serverseitiger Bearer-Token ordnet aktuell genau ein synthetisches Konto
zu; das ist keine allgemeine Benutzeranmeldung. Browser-Personas und
`X-Session-Id` sind keine Authentifizierung. Token nicht in öffentliche
Frontend-Builds übernehmen.

Private Dokumente, Profile und Formularentwürfe liegen getrennt vom
öffentlichen Index in `SV_PRIVATE_DB`, mit 24-Stunden-TTL bei Zugriff und
expliziter Sitzungs-Löschung. Diese Implementierung ist **nicht zustandslos**.
Private Antworten/Downloads verwenden `Cache-Control: no-store`.

Das Abfrageprotokoll speichert ausschließlich Toolname, festes Thema,
Trefferzahl und technische UTC-Zeit. Keine Originalfragen, Formularargumente,
Formularwerte, Konten oder Tokens. Nur erfolgreiche Nulltreffer von
`search_knowledge` erscheinen als mögliche Wissenslücken.

Azure-Schlüssel bleiben serverseitig. `/api/v1/frage` verwendet höchstens
fünf Fundstellen und veröffentlicht nur technisch geprüfte Originalzitate.
Ohne ausreichende Belege lautet die Antwort „Das weiß ich nicht.“.
Fragen werden bei vorhandenen Treffern an Azure übertragen; die Statistik
anonymisiert diese Übertragung nicht. Budget: zehn Aufrufe/Minute pro
Prozess, zwei gleichzeitig. Die Belegprüfung garantiert keine fachliche
Relevanz oder Aktualität.

Mit Azure-Konfiguration nutzt auch Samuels Dokumentauswertung den Dienst,
bei Bildern/Scans zur Transkription. Ohne Azure bleiben Text-PDFs regelbasiert.
Dokumente gehen nicht an den Embedding-Anbieter. Öffentliche Wissensabfragen
können mit Voyage-Konfiguration an Voyage übertragen werden.

## Prüfung und Auswertung

Vor jedem Push:

```bash
python -m pytest -q tests knowledge/tests
python -m pip check
```

Die Backend-Integration prüft die echte Knowledge-Bibliothek mit SQLite,
Embedded Qdrant, einem synthetischen Formular und Dokument; externe
Modellaufrufe werden nicht für diese Tests benötigt. Ein Knowledge-Test
benötigt den vollständigen bereitgestellten Formularbestand und wird ohne
Challenge-Daten übersprungen.

```bash
python -m backend.evaluate --fragen wissen/testfragen.yaml --top-k 5 --min-quote 1.0
```

YAML: `id`, `frage`, `expected_citations` mit `citation` und optionalem `quote`.
Treffer müssen alle erwarteten Zitate samt optionalen Textbelegen enthalten.
Fehlender/leerer Index ist ein Fehler. Die Starterfragen müssen noch fachlich
bestätigt werden; sie sind kein unabhängiger Qualitätsbenchmark.

## Betrieb

Markus + Codex betreuen Backend und Deployment, Samuel `knowledge/`, Yahir
`frontend/`. Vor Aufgaben [docs/aufgaben.md](docs/aufgaben.md) lesen.
[Serverbetrieb und Rückweg](docs/betrieb.md) beschreiben den aktuellen Stand.
Die private Remote-Umstellung ist separat von der neuen Backend-Auslieferung:
Auf dem Server läuft bis zum erfolgreichen Index-/API-Test der bisherige Stand.

Optional Docker (lokal noch kein laufender Docker-Daemon zur Build-Prüfung):

```bash
docker build -t sv-lotse-backend .
docker run --rm -p 127.0.0.1:8765:8000 --env-file .env \
  --mount type=bind,source="$PWD/.local",target=/app/.local sv-lotse-backend
```

Das eingebundene `.local`-Verzeichnis muss für den Containerbenutzer
schreibbar sein. Keine privaten `.env`-/Datenverzeichnisse werden ins Image
kopiert. Für öffentliche MCP-Verbindungen HTTPS und die konkrete Domain in
`SV_MCP_ALLOWED_HOSTS` konfigurieren; CORS nur für tatsächliche Frontends.
