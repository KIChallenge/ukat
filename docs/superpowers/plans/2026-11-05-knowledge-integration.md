# Knowledge-Vertrag: Backend-Integration

> **For agentic workers:** Execute inline with executing-plans, task by task. No feature delegation; independent review before publication.

**Goal:** Die 13 englischen Werkzeuge aus Samuels Vertrag unverändert über MCP und REST verfügbar machen; keine parallelen Fachwerkzeuge bauen.

**Architecture:** Ein Vertragsregister lädt Samuels JSON-Schema. Ein gemeinsamer Dispatcher prüft Ein- und Ausgaben, Anmeldung, Budget und Protokoll. Die Fachausführung wird aus `sv-knowledge` eingebunden, sobald Samuel die Laufzeit exportiert; fehlende Laufzeit erzeugt einen sichtbaren Fehler statt Beispieldaten.

**Tech Stack:** Python 3.12+, FastAPI, MCP 1.30.0, JSON Schema 2020-12, SQLite-Metadatenprotokoll.

## Global Constraints

- `knowledge/` unverändert aus `feat/knowledge-tool-contracts` übernehmen; Samuel owns embedding providers.
- Alle Namen, Beschreibungen und Schemas kommen aus `knowledge/contracts/sv-lotse-tools.schema.json`.
- Keine ursprünglichen deutschen Fachwerkzeuge weiterentwickeln oder registrieren.
- Keine Formularargumente/-werte, Namen, Kennungen, Originalfragen oder Tokens ins Protokoll.
- Private Werkzeuge nur mit serverseitigem Kontokontext. Unkonfigurierte Anmeldung bleibt gesperrt.
- Kein Hosting ändern. Vor jedem Push vollständige Tests.

## Schritte

- [ ] Vertragsregister: `backend/contracts.py`, `tests/test_contracts.py`. Samuels 32 Eingabe- und zehn Ausgabe-Fixtures prüfen, Byte-Limit und strikte Ganzzahlen testen. `ContractRegistry.validate_request(name, arguments) -> dict` liefert normalisierte Eingaben; `validate_response(name, payload)` prüft Erfolg oder Vertragsfehler.
- [ ] Dispatcher und Protokoll: `backend/tool_service.py`, `backend/runtime.py`, `backend/telemetry.py`. Bibliotheksadapter erwartet konfigurierbaren Export mit Signatur `execute_tool(name, arguments, *, account_id=None) -> dict`; synchron/asynchron möglich. Nur Metadaten protokollieren, Fehlertexte vereinheitlichen und Provider-Ausnahmen nie zurückgeben.
- [ ] Transport: `backend/main.py`, `tests/test_tools.py`, `tests/test_statistics.py`. Dynamisch alle 13 MCP-Tools und `POST /v1/tools/{name}` registrieren. REST/MCP-Parität, Authentifizierung und keine privaten Argumente im Log prüfen. Alte deutsche Endpunkte/Tools entfernen.
- [ ] Azure und Evaluation: `backend/assistant.py`, `backend/evaluate.py`, `wissen/testfragen.yaml`. Beide verwenden ausschließlich `search_knowledge`; Quellen sind `citation` und `read`. Erwartete Zitate und optionale Textbelege in YAML dokumentieren; Samuel muss Starterfragen fachlich bestätigen.
- [ ] Installations-/API-Vertrag, Aufgabenliste, OpenAPI, Lockdatei aktualisieren; Python 3.12/3.14, Knowledge-Tests und echten MCP-Client prüfen. Fehlende Tool-Laufzeit und Hosting-Installationsanforderungen ausdrücklich als offen kennzeichnen.

Beispiel für den Backend-Testaufruf:

```python
result = await service.execute('search_knowledge', {'query': 'Pflegegeld'})
assert result.status == 200
assert result.payload['results'][0]['citation']
```

Verifikation: `python -m pytest -q tests knowledge/tests`; kein Erfolg der Fachsuche wird ohne echte Bibliotheksausführung behauptet.
