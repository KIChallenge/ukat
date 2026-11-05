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
| Geheimnisse | Neue Version: `/etc/svagent/prototype.env`, root:svagent, 640; bisherige `svagent.env` als Rückweg erhalten |
| Daten / Index | `/var/lib/svagent/svbox-staging-20261105`, `/var/lib/svagent/index-20261105-voyage4` |
| Private Daten / Statistik | `/var/lib/svagent/private/private.sqlite`, `/var/lib/svagent/queries.sqlite` |
| Isolierte Releases | `/opt/svagent/releases/<commit>/{app,venv}`, aktiver Verweis `/opt/svagent/current` |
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
3. Beide Pakete pro Revision isoliert installieren. Geprüfter Updater:
   `ops/svagent-update.sh`; vor dem Wechsel serverseitig installieren.
   Lockdatei installieren, `uv-build==0.11.17` in die Release-venv aufnehmen,
   dann mit deren `bin` im PATH `pip install --no-deps -e ./knowledge -e .`.
   Kein globales Python-/uv-Upgrade. Neue Revision wird erst nach erfolgreicher
   Installation aktiviert; fehlgeschlagene Health-Prüfung oder Signalabbruch
   stellt den vorigen Code-Verweis wieder her. Tests decken diese Fälle ab.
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
Dokumentuploads wurde nur für `/api/v1/documents` eine Grenze von 16 MiB gesetzt,
`nginx -t` und reload erfolgreich. Keine allgemeinen Body-Limits anderer Sites
ändern. Der bestehende TLS-/Certbot-Betrieb bleibt erhalten.

Vor der Jury kann Markus die Automatik einfrieren lassen. Das Abschalten
und Löschen nach der Challenge ist ein separater späterer Auftrag.

## Prüfstand vor öffentlichem Wechsel

Download und vollständige Indexierung sind beendet: 14.261 Dateien,
27.584 Abschnitte, 14.899 dichte Vektoren, Build `ed60482da47112c4`.
Interne Vorschau als separater svagent-Dienst auf **18791**. Port 8791 ist
von einem anderen Dienst belegt und gehört nicht zu diesem Auftrag.
Vor öffentlicher Aktivierung oder CLI-Auswertung die Vorschau stoppen,
damit nur ein Prozess den eingebetteten Qdrant-Index geöffnet hält.

Der systemd-Drop-in verwendet `/opt/svagent/current/app`, die zugehörige
venv und `prototype.env`. Der Legacy-Release-Verweis ermöglicht den Rückweg.
Frontend bleibt ein separat gebautes Artefakt; Backend-Updater ersetzt es
nicht. Erst den kompatiblen Adapter veröffentlichen, dann Backend wechseln;
der Adapter kann bis dahin per 404 auf die bisherige PDF-Suche zurückfallen.
Nach Wechsel beide tatsächlichen Revisionen, öffentlichen Nutzerablauf und
MCP neu prüfen; Tools im ChatGPT-Plugin refreshen. Kein globaler Serverneustart.
