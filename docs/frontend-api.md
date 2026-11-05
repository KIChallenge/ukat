# Schnittstelle für das Dashboard-Team

Stand: 5. November 2026, erster Backend-Meilenstein. Alle Endpunkte sind
aktuell **nur lesend auf öffentlichen Unterlagen**, ohne Benutzerkonten.
Fallverwaltung, Uploads und Formularexport sind noch nicht implementiert.

## Lokal verbinden

Backend: `http://127.0.0.1:8765`

Interaktive OpenAPI-Dokumentation: `http://127.0.0.1:8765/docs`

CORS erlaubt `http://localhost:5173` und `http://127.0.0.1:5173`.
Weitere Frontend-Adressen müssen in `SV_CORS_ORIGINS` eingetragen werden.

```javascript
const response = await fetch(`${backendUrl}/api/v1/leistungen/suche`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ query: "Rehabilitation", limit: 5 }),
});
if (!response.ok) throw new Error(`Suche fehlgeschlagen: ${response.status}`);
const result = await response.json();
```

## Antwortvertrag

```json
{
  "query": "Rehabilitation",
  "hits": [
    {
      "title": "Titel der importierten Quelle",
      "excerpt": "Originalauszug aus einer einzelnen PDF-Seite",
      "source": {
        "document_id": "stabile-dokumentkennung",
        "filename": "datei.pdf",
        "sha256": "SHA-256 des vollständigen Quelldokuments",
        "page": 1
      }
    }
  ],
  "notice": "Hinweis auf Grenzen der Suche"
}
```

`page` ist die PDF-Seite, gezählt ab 1, nicht zwingend die gedruckte
Seitennummer. `excerpt` ist Klartext; in React als Text rendern, nie als HTML.
Es gibt derzeit keinen Download-Endpunkt; aus dem Dateinamen keinen Link erfinden.

## Zustände und Fehler

- Vor Suche: Eingabefeld mit Beispiel „Rehabilitation“.
- Während Suche: Ladezustand und wiederholtes Absenden verhindern.
- `hits: []`: „Keine passende Fundstelle gefunden. Versuche einen anderen Suchbegriff.“
- `GET /health` mit `knowledge_ready: false`: „Die Wissensbasis ist noch nicht importiert.“
- HTTP 422: ungültige Eingabe; `query` nach Trimmen 2–500 Zeichen,
  `limit` ganzzahlig 1–10; weitere Felder sind nicht zulässig.
- Netzwerkfehler/5xx: verständliche Fehlermeldung mit Wiederholen-Option.
- Fundstellen sind keine bestätigten Leistungsansprüche. Quellenhinweise immer anzeigen.

## Gemeinsames MCP-Werkzeug

`leistungen_suchen(query: str, limit: int = 5)` am Endpunkt `/mcp`
verwendet denselben Vertrag. Es liefert strukturierte JSON-Ergebnisse und
ist ausdrücklich als lesend gekennzeichnet.
