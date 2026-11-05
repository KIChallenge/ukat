# Backend: erster durchgängiger Meilenstein

Stand: 5. November 2026. Grundlage ist die im Chat bestätigte Architektur:
ein Python-Backend für MCP und Dashboard, gemeinsamer Wissensbestand,
später Azure-Modell, Fallverwaltung und Formularvorbereitung.

Dieser Meilenstein liefert ausschließlich öffentliche Dokumentensuche:
`GET /health`, `POST /api/v1/leistungen/suche` und MCP-Werkzeug
`leistungen_suchen` am Endpunkt `/mcp`. REST und MCP rufen dieselbe
Suchfunktion auf. Ergebnisse enthalten Originalauszüge, Dateiname, Seite
und SHA-256 des Quelldokuments. Sie stellen keine Anspruchsprüfung dar.

PDFs werden ausschließlich durch einen lokalen CLI-Import gelesen, nie
durch einen anonymen Upload-Endpunkt. SQLite FTS5 speichert eine Seite je
Passage. Eine leere Wissensbasis bleibt sichtbar leer. Suchtexte sind
maximal 500 Zeichen lang, Trefferzahlen auf 10 begrenzt. SQL-Parameter und
eine aus Worttokens gebildete FTS-Abfrage trennen Eingaben vom SQL-Code.

Es gibt in diesem Meilenstein keine privaten Fälle, Uploads, medizinische
Interpretation, Modellaufrufe oder Übermittlungen. Der Dienst bindet lokal;
ein öffentlicher Betrieb und persönliche Fälle werden separat abgesichert.
Quell-PDFs und Datenbank liegen im ignorierten Verzeichnis `.local/`.
Auch API-Schlüssel werden weder gespeichert noch veröffentlicht.

Prüfung: echte temporäre SQLite-Datenbank, REST-Anfragen und vollständiger
MCP-Handshake mit Werkzeugaufruf. Zusätzlich lokale Suche in bereitgestellten
Reha-Unterlagen. Das Frontend kann sofort mit dem OpenAPI-Vertrag arbeiten.
