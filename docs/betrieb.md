# Serverbetrieb und Rückweg

Stand 5. November 2026. Markus hat Codex die Übernahme bestätigt.
Nur svagent-Pfade auf `srv676018` bearbeiten; der Server beherbergt weitere
Kundenprojekte. Keine globalen Upgrades, fremden Dienste oder Container.

## Bereits umgestellt

- `/opt/svagent/app` verwendet den privaten Remote
  `git@github.com:Samuelk0nrad/sv-ki-challenge.git`.
- `/etc/svagent/deploy_key` ist ein dedizierter Read-only Deploy-Key, 600,
  ausschließlich auf dem Server. Samuel hat den öffentlichen Schlüssel im
  privaten Repo freigeschaltet. Kein Root-Zugangsschlüssel in GitHub Secrets.
- Push-URL des Servers: `DISABLED-SERVER-PUSH`.
- `/etc/svagent/branch` ist vorübergehend auf den **bisherigen geprüften
  Commit `76d920f6d26103c3c771c615e0cc1211eb3f778b`** festgelegt.
  Der laufende Stand hat `/health` mit 61 PDF-Seiten erfolgreich beantwortet.
  Das ist noch nicht das neue Knowledge-Backend.
- `svagent.service` und `svagent-update.timer` sind aktiv. Der Timer folgt
  aktuell der festgelegten Revision, keinen neuen Feature-Commits.
- Rückweg-Sicherung für diese Remote-Umstellung:
  `/etc/svagent/backups/20261105T151712Z` (`git-config`, `branch`, `update.sh`).
  Eine Wiederherstellung des öffentlichen Fetch-Remotes nur auf neue
  ausdrückliche Anweisung von Markus; keine öffentlichen Pushs.

## Pfade

| Bestandteil | Pfad |
| --- | --- |
| App / bisherige venv | `/opt/svagent/app`, `/opt/svagent/venv` |
| Geheimnisse | `/etc/svagent/svagent.env`, root:svagent, 640 |
| Daten / Index | `/var/lib/svagent/svbox`, `/var/lib/svagent/index` |
| Private Daten / Statistik | `/var/lib/svagent/private.sqlite`, `/var/lib/svagent/queries.sqlite` |
| Alter PDF-Bestand | `/var/lib/svagent/knowledge.sqlite`, `/var/lib/svagent/sources` |
| Update-Skript | `/usr/local/bin/svagent-update.sh` |
| nginx-Site | `/etc/nginx/sites-available/svagent.markusstoeger.com` |

Der Dienst läuft als `svagent`, localhost Port 8790, mit Schreibrecht nur
unter `/var/lib/svagent`. Alle Knowledge-Pfade explizit in der EnvironmentFile
setzen, insbesondere `SV_PRIVATE_DB`, damit private Daten nicht im Index
landen. Für Embedded Qdrant einen Prozess verwenden.

## Vor dem nächsten Backend-Deploy

1. Änderungen im privaten Feature-Branch prüfen; vollständige Tests vor Push.
2. Vollständige UC1-Daten direkt von SV-Box herunterladen, außerhalb von Git.
   Markus hat den Download und die Indexierung auf dem Server bestätigt.
3. Beide Pakete installieren: Lockdatei, dann `pip install --no-deps -e
   ./knowledge -e .`. Das bisherige Update-Skript installiert nur das Backend
   und muss vor Wechsel auf den neuen Backend-Commit angepasst werden.
4. Samuels `sv-knowledge build` und `index` in einem neuen Verzeichnis
   ausführen. SQLite, Qdrant und Formularvorlagen bilden eine zusammengehörige
   Revision. Den Live-Pfad während des Builds nicht verändern.
5. Echte `search_knowledge`-Suche, Quellenleser und Evaluationsfragen prüfen;
   `knowledge_ready: false` darf nicht als gesunder Wissensdienst gelten.
6. Erst dann Index-Verweis/Revision umstellen und den svagent-Dienst neu
   starten. Bei Fehlern Code, Konfiguration und Index gemeinsam zurücksetzen.
   Keine automatische Neuindexierung bei jedem Code-Push.
7. Vom öffentlichen HTTPS-Endpunkt Health, MCP und REST prüfen. Den
   tatsächlichen Dashboard-Ablauf separat gegen Yahirs aktuellen Stand prüfen.

## nginx und Frontend

`/api`, `/mcp`, `/health`, `/docs`, `/openapi.json`, `/redoc` gehen zum
Backend; `/` liefert das Dashboard aus `/var/lib/svagent/frontend`.
Kanonische neue REST-Pfade liegen deshalb unter `/api/v1/...`.
Der bisherige Suchpfad bleibt als ausdrücklich begrenzter PDF-Adapter
verfügbar. Azure-Quellenkarten und Health-Felder brauchen die im
[Frontend-Vertrag](frontend-api.md) beschriebene Umstellung.

nginx begrenzt aktuell auf 64 KiB und 10 Requests/s je IP. Vor größeren
Dokumentuploads nur für `/api/v1/documents` eine Grenze von 16 MiB setzen,
`nginx -t` prüfen, dann reload. Keine allgemeinen Body-Limits anderer Sites
ändern. Der bestehende TLS-/Certbot-Betrieb bleibt erhalten.

Vor der Jury kann Markus die Automatik einfrieren lassen. Das Abschalten
und Löschen nach der Challenge ist ein separater späterer Auftrag.
