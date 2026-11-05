# Gemeinsame Aufgabenliste — Team ukat

Vor jeder Aufgabe lesen. Vor Beginn den Status auf **in Arbeit** setzen;
nach Abschluss Ergebnis und verbleibende Einschränkungen eintragen.
Änderungen an gemeinsam genutzten Schnittstellen hier festhalten.

## Zuständigkeiten

| Verantwortlich | Bereich |
| --- | --- |
| Markus + Codex | `backend/`: Suche, Azure, Geschäftslogik, MCP-Werkzeuge und Dashboard-API; zugehörige Backend-Tests |
| Person 2 | Dashboard und Frontend |
| Person 3 | Synthesizer: sensible Daten behandeln, lesbare und strukturierte Ausgaben |
| Claude | Hosting, Deploy-Workflow und Connector-Anbindung; eigener Branch und eigener Worktree; keine Änderungen an `backend/` |

Claude konfiguriert das Backend über die Variablen aus `.env.example`,
insbesondere `SV_MCP_ALLOWED_HOSTS`. Erforderliche zusätzliche
Backend-Konfiguration zuerst hier als Abhängigkeit festhalten.

## Aufgaben und Status

| Aufgabe | Verantwortlich | Status | Ergebnis / nächster Schritt |
| --- | --- | --- | --- |
| Gemeinsame Suche über REST und MCP, PDF-Import | Codex | erledigt | Draft-PR #1, Branch `codex/backend-start`; sechs Tests unter Python 3.12/3.14 geprüft |
| Backend lokal als Grundlage starten | Codex | erledigt | Port 8765; 61 PDF-Seiten lokal importiert; keine Modellaufrufe und keine privaten Fälle |
| Laufende Hosting-Arbeiten an Claude abgeben | Codex | erledigt | Eigene Tunnel beendet; nicht committete Hosting-Entwürfe samt Testentwurf unter `.local/hosting-handoff/` gesichert und aus dem aktiven Arbeitsstand genommen; Backend unverändert |
| Hosting, Deploy-Workflow und echte Connector-Anbindung | Claude | in Arbeit | Live: `https://svagent.markusstoeger.com/mcp`, Auto-Update vom Branch alle 2 min, MCP-Client von außen geprüft; ChatGPT/Claude-Connector folgt. Siehe `docs/betrieb.md` |
| Azure-Assistent, nächste Backend-Ausbaustufe | Codex | offen | Vorgehensweise gemeinsam besprechen, bevor neue Funktionen umgesetzt werden |
| Dashboard und Frontend | Person 2 | zugewiesen | API-Vertrag: `docs/frontend-api.md` |
| Synthesizer | Person 3 | zugewiesen | Ein-/Ausgabe und Freigabeverhalten später gemeinsam abstimmen |

## Hosting-Erkenntnisse aus den bisherigen Versuchen

- Cloudflare Quick Tunnel: Aus dem aktuellen Netz keine erfolgreiche
  Verbindung zu TCP/UDP 7844. Der Versuch wurde beendet.
- Pinggy über SSH-Port 443: Verbindung erfolgreich; REST `/health` über
  die alternative Domain `.free.pinggy.net` erfolgreich mit HTTP 200 geprüft.
- Der erste MCP-Aufruf über Pinggy wurde vom Backend mit `421 Invalid Host
  header` abgelehnt. Der Tunnel kann `Host` auf `localhost:8765` setzen
  (`u:Host:localhost:8765`); diese Variante wurde noch nicht abschließend geprüft.
- Pinggy zeigt Browsern eine vorgeschaltete Seite. Der Header
  `X-Pinggy-No-Screen: 1` lieferte im Test JSON. Für Cross-Origin-Aufrufe
  benötigt dieser Header eine Backend-CORS-Freigabe; diese ist noch nicht umgesetzt.
- Pinggy Free endet nach 60 Minuten und vergibt beim Neustart neue URLs.
- Es gibt noch keine erfolgreich geprüfte ChatGPT-Installation des Connectors.
- Die lokalen Hosting-Entwürfe werden nur als ignorierte Übergabekopie in
  `.local/hosting-handoff/` aufbewahrt. Sie sind kein aktiver Hosting-Stand.
