# ChatGPT-Verbindung: geprüfter Stand

Stand: 5. November 2026, 18:07 Uhr (Wien). Der öffentliche Dienst läuft jetzt
auf Backend 0.2.0 (Revision `1d51175`) mit Frontend zuletzt `3d16bb4`. Keine Schlüssel
oder privaten Dokumente sind für diese Prüfung verwendet worden.

## Bereits tatsächlich nutzbar

Das Plugin **SV-Agent** war bereits installiert und mit der richtigen
MCP-Adresse ohne Authentifizierung verbunden. Vor dem Wechsel lieferte ein
echter Plugin-Aufruf von `leistungen_suchen` zwei ÖGK-Rehabilitationstreffer
auf Seiten 31 und 47.

Nach dem öffentlichen Wechsel wurde auf der bestehenden ChatGPT-Verbindung
**Tools aktualisieren** ausgeführt. Die App-Detailansicht zeigt jetzt alle
14 englischen Vertragsnamen, darunter `search_knowledge` und
`read_law_section` (12 als Read, 2 als Write gekennzeichnet). Keine
Neuinstallation und keine Änderung von Authentifizierung oder Berechtigungen.
Ein unabhängiger ChatGPT-Webchat im **Chat-Modus** mit `@SV-Agent` wurde
anschließend vollständig geprüft. `search_knowledge` wurde mit
`query: "Pflegegeld Voraussetzungen"`, `limit: 2` verwendet. Die fertige
Antwort nennt die beiden gelieferten Quellen **SV-Lotse Leistungskatalog:
Pflegegeld** und **§ 4 BPGG**, einschließlich der zugehörigen `read`-Verweise.
Unter dem Dauerbutton ist die Werkzeugaktivität „Recherchierte
Voraussetzungen für Pflegegeld“ sichtbar. Der Chat meldet alle sechs
Quellentypen durchsucht, `degraded: false`, `partial: false`,
`truncated: false` und benennt ausdrücklich die unvollständigen Textauszüge.
Die gesamte ChatGPT-Antwort dauerte in diesem Pro-Test 1 Minute 10 Sekunden;
das ist kein gemessener reiner MCP-Serverdurchsatz.

[Belegchat im angemeldeten Nutzerkonto](https://chatgpt.com/c/6aecb6ff-6160-8328-8cda-144dcef79931).
Der Chat wurde nicht öffentlich geteilt. Keine privaten Werkzeuge wurden
aufgerufen. Damit ist neben dem direkten MCP-Smoke auch der unabhängige
ChatGPT-Webablauf mit dem neuen englischen Suchwerkzeug belegt.

| Prüfung am öffentlichen Dienst | Ergebnis |
| --- | --- |
| Verbindungsadresse | `https://svagent.markusstoeger.com/mcp` |
| HTTPS | Vertrauenskette und Hostname geprüft; TLS 1.3; Zertifikat bis 3. Februar 2027 |
| MCP `initialize` | HTTP 200, ausgehandeltes Protokoll `2025-03-26` |
| Transport | Streamable HTTP; JSON-Antworten, keine Sitzungs-ID erforderlich |
| MCP `tools/list` | 14 englische Werkzeuge; auch in ChatGPT nach Refresh sichtbar |
| MCP `tools/call` | Öffentliche neue Tools im Live-Smoke erfolgreich; privates `prefill_form` ohne Authentifizierung 401 |
| Öffentliche Health-Abfrage | Version `0.2.0`, Laufzeit und Knowledge bereit |
| Neue REST-Inventarliste | `/api/v1/tools` öffentlich verfügbar |

## Öffentlicher Wechsel abgeschlossen

Yehors Adapter zeigt die neue API-Form `citation` und `read` an. Backend,
REST, MCP und Azure wurden auf der öffentlichen Domain geprüft. Die
MCP-Adresse hat sich nicht geändert. Die interne Vorschau auf Port 18791
ist kein ChatGPT-Verbindungsendpunkt.

Bestehende Sitzungen können die alte Werkzeugliste zwischengespeichert
haben. Nach dem bestätigten Refresh einen neuen Chat mit `@SV-Agent`
verwenden. Nicht erneut das alte deutsche Werkzeug aufrufen.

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

Prüfauftrag für einen neuen Webchat:

> Verwende ausschließlich SV-Agent. Rufe search_knowledge zur Frage
> „Welche Voraussetzungen nennt die Quelle für Pflegegeld?“ auf. Nenne die
> tatsächlich gelieferten Quellen und verwende read_law_section oder
> read_source_page, wenn der Treffer einen passenden read-Verweis enthält.
> Gib keine Anspruchszusage. Wenn das Werkzeug fehlt oder scheitert, sage das.

Abnahme: Toolname und Werkzeugausführung im Chat sichtbar, Treffer mit
`citation`/`read`, Quellenbezug in der Antwort; kein Rückgriff auf erfundene
Quellen. Alte Sitzungen mit dem zwischengespeicherten deutschen Toolnamen
sind dafür kein ausreichender Nachweis.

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

- Für private ChatGPT-Werkzeuge: gesonderter authentifizierter Nutzerablauf
  samt Berechtigungs- und Löschprüfung. Öffentliche Suche funktioniert ohne ihn.

Diese Prüfung hat nur die Tool-Metadaten der bestehenden öffentlichen
Plugin-Verbindung aktualisiert. Serverkonfiguration, Dienste,
Plugin-Berechtigungen und Authentifizierung wurden nicht verändert. Nichts
gepusht.
