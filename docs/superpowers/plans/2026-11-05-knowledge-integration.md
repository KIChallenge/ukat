# Knowledge-Vertrag: Backend-Integration

> **For agentic workers:** Execute inline with executing-plans, task by task. No feature delegation; independent review before publication.

**Goal:** Die 14 englischen Werkzeuge aus Samuels Vertrag unverändert über MCP und REST verfügbar machen; keine parallelen Fachwerkzeuge bauen.

**Architecture:** Ein Vertragsregister lädt Samuels JSON-Schema. Ein gemeinsamer Dispatcher prüft Ein- und Ausgaben, Anmeldung, Budget und Protokoll. Die Fachausführung wird aus `sv-knowledge` eingebunden, sobald Samuel die Laufzeit exportiert; fehlende Laufzeit erzeugt einen sichtbaren Fehler statt Beispieldaten.

**Tech Stack:** Python 3.12+, FastAPI, MCP 1.30.0, JSON Schema 2020-12, SQLite-Metadatenprotokoll.

## Global Constraints

- `knowledge/` unverändert aus `feat/knowledge-tool-contracts` übernehmen; Samuel owns embedding providers.
- Alle Namen, Beschreibungen und Schemas kommen aus `knowledge/contracts/sv-lotse-tools.schema.json`.
- Keine ursprünglichen deutschen Fachwerkzeuge weiterentwickeln oder registrieren.
- Keine Formularargumente/-werte, Namen, Kennungen, Originalfragen oder Tokens ins Protokoll.
- Private Werkzeuge nur mit serverseitigem Kontokontext. Unkonfigurierte Anmeldung bleibt gesperrt.
- Markus hat Server/Deployment-Übernahme bestätigt. Ausschließlich privates Repository und svagent-Pfade; vor jedem Push vollständige Tests.

## Schritte

- [x] Vertragsregister: `backend/contracts.py`, `tests/test_contracts.py`. Samuels 32 Eingabe- und zehn Ausgabe-Fixtures prüfen, Byte-Limit und strikte Ganzzahlen testen. `ContractRegistry.validate_request(name, arguments) -> dict` liefert normalisierte Eingaben; `validate_response(name, payload)` prüft Erfolg oder Vertragsfehler.
- [x] Dispatcher und Protokoll: `backend/tool_service.py`, `backend/runtime.py`, `backend/telemetry.py`. Bibliotheksadapter erwartet konfigurierbaren Export mit Signatur `execute_tool(name, arguments, *, account_id=None) -> dict`; synchron/asynchron möglich. Nur Metadaten protokollieren, Fehlertexte vereinheitlichen und Provider-Ausnahmen nie zurückgeben.
- [x] Transport: `backend/main.py`, `tests/test_tools.py`, `tests/test_statistics.py`. Dynamisch alle 14 MCP-Tools und `POST /v1/tools/{name}` registrieren. REST/MCP-Parität, Authentifizierung und keine privaten Argumente im Log prüfen. Alte deutsche Endpunkte/Tools entfernen.
- [x] Azure und Evaluation: `backend/assistant.py`, `backend/evaluate.py`, `wissen/testfragen.yaml`. Beide verwenden ausschließlich `search_knowledge`; Quellen sind `citation` und `read`. Erwartete Zitate und optionale Textbelege in YAML dokumentieren; Samuel muss Starterfragen fachlich bestätigen.
- [x] Installations-/API-Vertrag, Aufgabenliste, OpenAPI, Lockdatei aktualisieren; Python 3.12/3.14, Knowledge-Tests und echten MCP-Client prüfen. Fehlende Tool-Laufzeit und Hosting-Installationsanforderungen ausdrücklich als offen kennzeichnen.

Beispiel für den Backend-Testaufruf:

```python
result = await service.execute('search_knowledge', {'query': 'Pflegegeld'})
assert result.status == 200
assert result.payload['results'][0]['citation']
```

Verifikation: `python -m pytest -q tests knowledge/tests`; kein Erfolg der Fachsuche wird ohne echte Bibliotheksausführung behauptet.

Nachfolgearbeit: Private Remote-Umstellung ist umgesetzt; vollständiger Quellen-Download, serverseitiger Index und kontrollierte Live-Auslieferung stehen noch aus.
