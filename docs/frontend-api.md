# Schnittstelle für das Dashboard-Team

Stand: 5. November 2026, Backend-Ausbau gemäß Prioritäten 14:30. Alle
Fachfunktionen verwenden freigegebene Unterlagen, ohne Benutzerkonten.
Abfragen erzeugen ausschließlich anonyme Einträge im lokalen Themenprotokoll.
Fallverwaltung, Uploads und Formularexport sind noch nicht implementiert.

> Aktuelle Umsteuerung: Die Fachwerkzeuge werden auf Samuels Paket
> `sv-knowledge` und dessen 13 englische Vertragsnamen umgestellt.
> `leistungen_suchen` wird durch `search_knowledge` ersetzt. Die unten
> beschriebenen deutschen Werkzeuge sind der bisherige Entwurfsstand und
> werden nicht weitergebaut. Verbindlicher neuer Vertrag folgt mit
> `knowledge/contracts/sv-lotse-tools.schema.json`; siehe `docs/aufgaben.md`.

## Bisheriger Entwurfsstand 14:30

### Quellen und Vorbereitung

- `POST /api/v1/zustaendigkeit` mit `{"lebenssituation":"Rehabilitation"}`:
  `traeger` (Name + `beleg` als Fundstelle), `quellen`, `offene_punkte`, `hinweis`.
  Das sind belegte Nennungen, keine endgültige Zuständigkeitsentscheidung.
- `POST /api/v1/antrag` mit `{"anliegen":"Rehabilitation"}`:
  `formulare`, `unterlagen` (beides Fundstellen), `stellen` (Name + Beleg),
  `quellen`, `offene_punkte`, `hinweis`. Keine persönlichen Angaben senden;
  das Backend füllt keine personenbezogenen Formularfelder aus.
- `GET /api/v1/quellen?limit=50&offset=0`: `gesamt`, `quellen`, `limit`,
  `offset`, `hinweis`. Jede Quelle enthält `document_id`, `title`, `filename`,
  `sha256`, `seiten_indexiert`, `datenstand` und `importiert_am`.
  `datenstand: null` heißt unbekannt; Importdatum ist kein Gültigkeitsdatum.

### Anonyme Statistik

`GET /api/v1/statistik` liefert:

```json
{
  "gesamt": 12,
  "ohne_treffer": 3,
  "themen": [{"thema":"rehabilitation","anzahl":8,"ohne_treffer":1}],
  "wissensluecken": [{"thema":"rehabilitation","frage_kurz":"Frage zum Thema rehabilitation","anzahl":1,"zuletzt":"2026-11-05T13:30:00+00:00"}],
  "letzte_abfragen": [{"thema":"rehabilitation","frage_kurz":"Frage zum Thema rehabilitation","trefferzahl":0,"zeitpunkt":"2026-11-05T13:30:00+00:00"}],
  "quelle": "Lokales anonymes Abfrageprotokoll",
  "hinweis": "Es werden ausschließlich feste Themenzusammenfassungen gespeichert."
}
```

Leerer Bestand: Zähler `0`, alle Listen leer. `wissensluecken` fasst
Nulltreffer pro Thema zusammen; `letzte_abfragen` enthält maximal 50
Einträge, neueste zuerst. Zeiten sind UTC/ISO 8601; im Dashboard lokal
darstellen. Statistikabrufe und interne Suchläufe zählen nicht als Fragen.

**Datenschutz:** `frage_kurz` ist absichtlich keine abgeschnittene Originalfrage.
Es wird nur ein festes Themenlabel gespeichert. Damit gelangen auch
unbekannte Personennamen, SV-Nummern und Geburtstage nicht in diese
Statistik. Unbekannte Themen heißen `sonstiges`; Detailfragen für die
Knowledge Base müssen separat mit synthetischen Beispielen abgestimmt werden.

### Azure-Antwort

`POST /api/v1/frage` mit `{"frage":"Was ist Rehabilitationsgeld?"}`.
`frage`: getrimmt 2–500 Zeichen; keine weiteren Felder. Nur synthetische
Situationen verwenden und im Frontend darauf hinweisen. Die Frage wird an
Azure übertragen; das anonyme Statistikprotokoll ist keine Anonymisierung
dieser Übertragung. Der Azure-Schlüssel bleibt ausschließlich auf dem Server.

Antwortfelder:

| Feld | Bedeutung |
| --- | --- |
| `status` | `belegt` oder `nicht_belegt` |
| `antwort` | Anzeigetext; bei `belegt` geprüfte Originalzitate mit `[Q1]` usw. |
| `quellen` | Verwendete Fundstellen wie unten, ergänzt um `id` (`Q1`, ...); IDs gelten nur für diese Antwort |
| `aussagen` | Liste mit `text`, `quellen_id`, `beleg`; `text` entspricht dem technisch geprüften Originalbeleg |
| `modell` | Konfigurierter Azure-Deployment-Name oder `null`, wenn keine belegte Modellantwort vorliegt |
| `hinweis` | Grenzen der Orientierung; sichtbar anzeigen |

Bei der Belegprüfung werden Leerraum und PDF-Silbentrennungen zwischen
Buchstaben vereinheitlicht; Zahlenbereiche bleiben erhalten. Ein zusätzliches
äußeres Anführungszeichenpaar darf entfallen.

Das Backend veröffentlicht nur überprüfte Zitate, keine frei formulierten
Modell-Paraphrasen. Ein echtes Zitat garantiert noch keine fachliche
Relevanz oder Aktualität. Quellen mit Datei und PDF-Seite sichtbar neben
der Antwort anzeigen; Text als Klartext rendern.

Ohne Treffer oder bei nicht belegbarer Ausgabe kommt HTTP 200 mit
`status: "nicht_belegt"`, `antwort: "Das weiß ich nicht. …"`, `quellen: []`,
`aussagen: []`, `modell: null`. Keine leeren Quellenkarten anzeigen und kein
Ergebnis als Anspruchsentscheidung darstellen.

Fehler (jeweils JSON mit `detail`):

- HTTP 422: ungültige Frage.
- HTTP 429: gemeinsames KI-Budget ausgeschöpft; `Retry-After: 60`. Wiederholen nach Wartezeit ermöglichen.
- HTTP 503: Azure serverseitig nicht konfiguriert oder Zugang abgelehnt; Suche und übrige Werkzeuge bleiben verfügbar.
- HTTP 502: KI-Dienst oder KI-Ausgabe fehlerhaft/unvollständig.
- HTTP 504: Zeitüberschreitung. Eingabe erhalten und Wiederholen anbieten.

Während des Aufrufs Ladezustand anzeigen und doppeltes Absenden verhindern.
Die Standardgrenzen sind zehn Aufrufe pro Minute je Backend-Prozess,
höchstens zwei gleichzeitig und 30 Sekunden für den Azure-HTTP-Aufruf.
Die Statistik zählt die gefundenen Fundstellen vor dem Modellaufruf;
`nicht_belegt` nach der Modellprüfung ist nicht automatisch ein Nulltreffer.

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

## Gemeinsame MCP-Werkzeuge

Am Endpunkt `/mcp`, alle als lesend gekennzeichnet und mit denselben
Fachfunktionen wie REST:

| Werkzeug | Eingabe | REST-Gegenstück |
| --- | --- | --- |
| `leistungen_suchen` | `query`, optional `limit` (1–10, Standard 5) | `POST /api/v1/leistungen/suche` |
| `zustaendigkeit_finden` | `lebenssituation` | `POST /api/v1/zustaendigkeit` |
| `antrag_vorbereiten` | `anliegen` | `POST /api/v1/antrag` |
| `quellen_auflisten` | optional `limit` (1–100, Standard 50), `offset` (ab 0) | `GET /api/v1/quellen` |

Die drei Texteingaben sind jeweils 2–500 Zeichen nach Trimmen; unbekannte
Argumente werden abgelehnt. Kein Werkzeug füllt persönliche Felder aus.
Antragsvorbereitung und Zuständigkeit liefern bei fehlenden Belegen offene
Punkte, keine geratenen Stellen oder Formulare. Die konservativen Regeln
berücksichtigen explizite Kontakt-/Zuständigkeitsbelege und Negationen;
eine individuelle Versicherungszuordnung erfordert fachliche Prüfung.
Azure `/api/v1/frage` ist eine zusätzliche REST-Funktion, kein fünftes MCP-Werkzeug.
