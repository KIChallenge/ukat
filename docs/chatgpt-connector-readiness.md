# ChatGPT-Verbindung: geprüfter Stand

Stand: 5. November 2026, 17:48 Uhr (Wien). Diese Momentaufnahme unterscheidet
den öffentlichen Dienst von der internen Backend-Vorschau. Keine Schlüssel
oder privaten Dokumente sind für diese Prüfung verwendet worden.

## Bereits tatsächlich nutzbar

Das Plugin **SV-Agent** stellt in der aktiven Codex-Sitzung das Werkzeug
`leistungen_suchen` bereit. Ein echter Aufruf über dieses verbundene Plugin
mit `query: "Rehabilitation"`, `limit: 2` hat zwei Originalstellen aus dem
ÖGK-Serviceratgeber, Seiten 31 und 47, geliefert (`isError: false`).

Das belegt einen funktionierenden Connector in dieser Sitzung. Es belegt
keine separate Neuinstallation oder einen vollständigen Nutzerablauf in
einem unabhängigen ChatGPT-Webchat.

| Prüfung am öffentlichen Dienst | Ergebnis |
| --- | --- |
| Verbindungsadresse | `https://svagent.markusstoeger.com/mcp` |
| HTTPS | Vertrauenskette und Hostname geprüft; TLS 1.3; Zertifikat bis 3. Februar 2027 |
| MCP `initialize` | HTTP 200, ausgehandeltes Protokoll `2025-03-26` |
| Transport | Streamable HTTP; JSON-Antworten, keine Sitzungs-ID erforderlich |
| MCP `tools/list` | Ein Werkzeug: `leistungen_suchen` |
| MCP `tools/call` | HTTP 200; echte Suchtreffer mit Dateiname und Seite |
| Öffentliche Health-Abfrage | Version `0.1.0`, 61 importierte PDF-Seiten |
| Neue REST-Inventarliste | `/api/v1/tools` derzeit HTTP 404 |

## Neue Version noch nicht öffentlich

Die interne Vorschau meldet Version `0.2.0`, `runtime_ready: true`,
`knowledge_ready: true` und alle 14 englischen Vertragsnamen. Der konfigurierte
Hostschutz erlaubt die öffentliche Domain einschließlich Port 443 sowie
lokale Prüfungen. Die Vorschau auf Port 18791 ist kein öffentlicher
ChatGPT-Verbindungsendpunkt.

Der öffentliche Wechsel wartet auf Yehors Frontend-Adapter: Die bisherige
Oberfläche erwartet `source.filename/page`; die neue API verwendet
`citation` und `read`. Die MCP-Adresse bleibt beim Wechsel gleich.

Nach dem Backend-Wechsel muss die bestehende Plugin-Verbindung ihre Tools
und Metadaten neu einlesen. Erst danach lässt sich in einem neuen Chat
`search_knowledge` statt `leistungen_suchen` prüfen. Eine erneute Installation
ist bei funktionierender bestehender Verbindung nicht der erste Schritt.

## Installation beziehungsweise Aktualisierung

Die aktuelle [offizielle OpenAI-Anleitung](https://developers.openai.com/api/docs/guides/custom-mcp-server)
beschreibt die Einrichtung auf der ChatGPT-Webseite über **Plugins → Plus →
Add custom MCP server**. Name: **SV-Agent**. Server URL:
`https://svagent.markusstoeger.com/mcp`. Für die öffentliche Recherche ist
**No authentication** vorgesehen. Danach die angezeigten Risiken prüfen,
als Plugin anlegen, installieren und in einem neuen Chat mit `@SV-Agent`
auswählen. Workspace-Rechte können diese Funktionen beschränken.

Bei der bestehenden Verbindung zuerst die Plugin-Detailseite öffnen und
Tools/Verbindung aktualisieren. OpenAI beschreibt diesen Refresh ausdrücklich
für Änderungen an Tools und Metadaten in der
[MCP-Schnellstart-Anleitung](https://developers.openai.com/plugins/build/app-quickstart).

Prüfauftrag für den neuen Webchat nach dem Wechsel:

> Verwende ausschließlich SV-Agent. Rufe search_knowledge zur Frage
> „Welche Voraussetzungen nennt die Quelle für Pflegegeld?“ auf. Nenne die
> tatsächlich gelieferten Quellen und verwende read_law_section oder
> read_source_page, wenn der Treffer einen passenden read-Verweis enthält.
> Gib keine Anspruchszusage. Wenn das Werkzeug fehlt oder scheitert, sage das.

Abnahme: Toolname und Werkzeugausführung im Chat sichtbar, Treffer mit
`citation`/`read`, Quellenbezug in der Antwort; kein Rückgriff auf erfundene
Quellen. Der aktuelle alte Stand lässt sich entsprechend mit
`leistungen_suchen` und „Rehabilitation“ prüfen.

## Öffentliche und private Werkzeuge

Die neuen öffentlichen Werkzeuge sind `search_knowledge`, `read_law_section`,
`read_source_page`, `list_sources`, `list_benefits`, `get_benefit`,
`lookup_medication`, `list_forms` und `get_form`.

`prefill_form`, `get_profile`, `update_profile`, `list_documents` und
`extract_document_facts` bleiben ohne geprüfte Authentifizierung gesperrt.
Ein vorhandener serverseitiger Test-Bearer-Token ist keine vollständig
umgesetzte ChatGPT-Anmeldung. Die dokumentierte Web-Einrichtung unterstützt
OAuth beziehungsweise keine Authentifizierung; ein OAuth-Flow für diese
privaten Werkzeuge ist derzeit nicht nachgewiesen. Keine Schlüssel oder
Testkonten-Tokens in Plugin-Beschreibungen, Chattexte oder öffentliche
Frontend-Bundles eintragen. Private Funktionen für die Demo weiterhin als
aufgezeichnet kennzeichnen, bis ein eigener authentifizierter Ablauf
abgenommen ist.

Die öffentliche MCP-Verbindung nutzt das Modell des ChatGPT-Chats. Der
serverseitige Azure-Agent hinter `/api/v1/frage` ist ein eigener Nutzerweg;
seine Fertigstellung ist keine Voraussetzung für einen MCP-Suchaufruf.

## Noch offen

- Gemeinsamer öffentlicher Wechsel auf die neue Backend-/Frontend-Version.
- Refresh der bestehenden SV-Agent-Verbindung auf die englischen Tools.
- Vollständiger Test im unabhängigen ChatGPT-Webchat; bisher in dieser
  Prüfung keine Kontoeinstellung verändert und keine Neuinstallation vorgenommen.
- Für private ChatGPT-Werkzeuge: gesonderter authentifizierter Nutzerablauf
  samt Berechtigungs- und Löschprüfung. Öffentliche Suche funktioniert ohne ihn.

Diese Prüfung hat weder Serverkonfiguration noch Dienste, Plugin-Berechtigungen
oder Kontoeinstellungen verändert und nichts gepusht.
