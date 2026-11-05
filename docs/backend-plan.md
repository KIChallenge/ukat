# Backend Implementation Plan

**Goal:** Eine gemeinsame, quellenbelegte Dokumentensuche für REST und MCP.
**Architecture:** FastAPI und offizielles MCP Python SDK teilen einen
SQLite-FTS5-Wissensspeicher; PDF-Import nur lokal als CLI.
**Tech Stack:** Python 3.12+, FastAPI, MCP SDK 1.30, SQLite, pypdf, pytest.

## Grenzen

- Keine privaten Daten und keine Modellaufrufe im ersten Meilenstein.
- `/mcp` verwendet Streamable HTTP, stateless und JSON-Antworten.
- Identische Validierung und Ergebnisse bei REST und MCP.
- Leere Datenbasis, ungültige Eingaben und leere Trefferlisten sind explizit.

## Aufgabe 1: Gemeinsame Suche, REST, MCP und Import

Dateien: `backend/models.py`, `backend/knowledge.py`, `backend/main.py`,
`backend/ingest.py`, `tests/test_backend.py`, `pyproject.toml`.

- [x] Tests mit temporärem Wissensbestand schreiben. Eine bekannte Passage
  muss inklusive Seite und SHA gefunden werden; unbekannte Suche bleibt leer.
  REST und MCP müssen denselben Treffer liefern. Leere/zu lange Suchtexte
  und Limits außerhalb 1–10 werden abgelehnt.
- [x] Tests vor der Implementierung ausführen:
  `.venv/bin/python -m pytest -q`; erwartet: fehlendes Backend.
- [x] Pydantic-Vertrag, parametrisierte FTS-Suche, FastAPI-Routen und MCP
  mit gemeinsam verwaltetem ASGI-Lifespan implementieren.
- [x] CLI `python -m backend.ingest datei.pdf --title Titel` implementieren;
  Seiten samt Dokumenthash importieren; Wiederholung ersetzt denselben
  Dokumentbestand ohne Verdopplung.
- [x] Tests erneut ausführen und tatsächlichen MCP-Client gegen den laufenden
  lokalen Server prüfen; danach bereitgestellte Reha-PDFs importieren.
- [x] README, Frontend-Vertrag, Dockerfile und GitHub-Testworkflow ergänzen.
- [x] Tests, OpenAPI, Geheimnisprüfung und Git-Diff prüfen; Backend-Branch
  für Commit und Pull Request vorbereiten.
