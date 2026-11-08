# Gemeinsame Aufgabenliste — Team ukat

## Verbindlicher Auftrag vom 6. November: Katalog und Index

Aktive Codebasis ist wieder **KIChallenge/ukat, main**. Codex arbeitet ausschließlich
auf `codex/catalog-index-20261106` und liefert einen PR; **Claude merged**. Keine
direkten Pushs auf main. **srv676018 wird nur von der Claude-Session bespielt**;
Codex verändert den Server nicht. Der Mac-Relay übernimmt ukat/main automatisch.
Diese aktuelle Vorgabe ersetzt die historischen Betriebsfreigaben weiter unten.

- [x] Quellenbelegte Katalogergänzungen für Kinderimpfprogramm, Pflegeberatung,
  Angehörigenbonus, Ersatzpflege, Pflegekarenz, 24-h-Betreuung und Bewegung/Kurse.
- [x] Vollständigen UC1-Bestand lokal bauen und neu indexieren; SQLite, Qdrant und
  Formularvorlagen als zusammengehöriges Artefakt mit Prüfsummen vorbereiten.
- [x] Quellen-/Retrievalprüfung, vollständige Tests und PR-Unterlagen mit genauer
  Übergabe an Claude vorbereitet. Fehlende Belege als Wissensgrenze dokumentiert.
- [ ] Claude: PR prüfen/mergen, Index übernehmen und tatsächlichen Live-Chat prüfen.

Lokal abgenommen: 20 Katalogeinträge, Parser5 (Aufzählungsnachsätze korrigiert),
Pflegegeldbeträge2026 mit Quellenbeleg. Die beiden Zusätze wurden von Markus
gesondert freigegeben. Build `857e341955282ed7`:27698Chunks/14979Dense-Vektoren,
Voyage voyage-4-large/1024.18/18 gezielte Fälle hybrid und18/18 keyword;
1023Tests bestanden/1 übersprungen. Offline-Übernahme mit vollständigem neuen
öffentlichen Index und synthetischem privatem Altbestand geprüft: private
Vektoren/Aliasse/DB bleiben erhalten. Archiv-Prüfsumme und alle Manifestdateien
nach Entpacken verifiziert. Kein Serverzugriff und kein Deployment durch Codex.

Übergabe: `knowledge/docs/catalog-index-handoff-20261106.md`. Das dort genannte
lokale98MB-Archiv enthält SQLite, Qdrant, sieben leere Formularvorlagen,
Indexzustand, Prüfsummen und öffentliche Prüfberichte; keine privaten Daten
oder Schlüssel. Der Code-Merge allein ist noch keine Index-Aktivierung.


## Historischer Stand vom 5. November (durch obigen Auftrag übersteuert)

## Repository und Betrieb — Abstimmung vom 5. November

Aktive Arbeit ausschließlich im **privaten** Repository
`Samuelk0nrad/sv-ki-challenge`. Keine Pushs, PR-Merges oder Kommentare mehr
in `KIChallenge/ukat`. Die Rückübertragung zur offiziellen Abgabe morgen
ist eine spätere, gesonderte Aktion. Der lokale öffentliche Remote ist für
Pushs gesperrt.

Markus hat die Übergabe von **Server und Deployment an Codex** bestätigt.
Nur svagent-spezifische Pfade auf `srv676018` bearbeiten; andere Projekte
bleiben außerhalb des Auftrags. Vor jedem Push vollständige Tests. Der
Server liest bereits aus dem privaten Remote und bleibt bis zum geprüften
Knowledge-Deploy auf der bisherigen Revision festgelegt; Rückweg gesichert.

Verbindliche Statuskommunikation (Markus): „implementiert“, „getestet“,
„auf öffentlicher Domain deployed“ und „im Frontend angebunden“ getrennt
benennen. Nicht deployte Änderungen und offene Frontend-Anbindungen immer
explizit nennen, bevor etwas als fertig bzw. zur Weitergabe an das Team
bereit bezeichnet wird. Bei Übergaben konkrete Basis-URL und Live-Status
angeben; ein Push oder erfolgreicher lokaler Test ist kein Deployment.

Vor jeder Aufgabe lesen und Status pflegen. Maßgeblicher Werkzeugvertrag:
`knowledge/contracts/sv-lotse-tools.schema.json`, aktuell **14 englische
Namen**. Alle geplanten Funktionen bleiben im Umfang. Unfertige Funktionen
werden als nicht verfügbar gekennzeichnet; keine Beispieldaten als echte
Ergebnisse ausgeben.

## Zuständigkeiten

| Wer | Bereich |
| --- | --- |
| Markus + Codex | Backend, MCP-/REST-Adapter, Dashboard-API, Protokoll, Azure, Server und Deployment |
| Yahir / Frontend-Team | `frontend/`, Dashboard und Nutzerabläufe; verbindlicher Vertrag in `docs/frontend-api.md` |
| Samuel | `knowledge/`: Fachfunktionen, Quellen, Formulare, Dokumente/Profil und konfigurierbare Embeddings |
| Claude | Übergabe abgeschlossen; Hosting-Kontext liegt Markus als Übergabedokument vor |

## Prioritäten und Stand

| Nr. | Aufgabe | Wer | Status / Abnahme |
| --- | --- | --- | --- |
| 1 | Basis PR #1 | Team | Im bisherigen öffentlichen Repository bereits gemergt. Weitere Integration nur privat |
| 2 | Knowledge-Bibliothek und englische Tools | Codex + Samuel | Adapter, Vertragsprüfung und Registrierung aller 14 Namen umgesetzt; echter SQLite-/Qdrant-Test erfolgreich. Samuels Profile-/Dokument-Branch integriert; Paket enthält Funktionen für alle 14 Namen |
| 3 | Anonymes Protokoll und Statistik | Codex | Nur Toolname, festes Thema, Trefferzahl, UTC-Zeit. Keine Originalfragen, Formularargumente/-werte, Konten oder Tokens. Fehler werden nicht als Wissenslücken gezählt |
| 4 | Retrieval-Auswertung | Codex + Samuel | Samuels Export mit 14 Suchfragen gegen öffentliche REST-Suche bei Top6 ausgeführt: 14/14 mit erwarteter Quelle, beide Textbelege korrekt; kein technischer Fehler. Kein Nachweis der gesamten 53 Szenarien oder medizinischer Sicherheit |
| 5 | Azure `/api/v1/frage` | Codex | Öffentlicher Wechsel abgeschlossen, echter Azure-Agent und Browserantwort mit Quellen geprüft. Getrennte englische Erklärung in interner Vorschau echt geprüft |
| 6 | Embedding-Anbieter | Samuel | Abgestimmt: Voyage voyage-4-large/1024, Stichwort-Rückfall. Azure nur LLM/Dokumentverarbeitung; kein zweiter Embedding-Anbieter |
| 7 | Formulare anbinden | Codex | Lokal geprüft: private Tool-Aufrufe, Upload, Auswertung, PDF-Download und Sitzungs-Löschung. Kontokontext serverseitig; keine allgemeine Benutzeranmeldung |
| 8 | Installation / API-Dokumentation | Codex | Lockdatei, Docker, `.env.example`, OpenAPI und Frontend-Vertrag ergänzt; isolierter Release-Updater installiert, Fehler-/Rollbacktests und Review grün |
| 9 | Privates Deployment übernehmen | Codex + Samuel | Privater Read-only Remote, Sicherungen, Download und Index abgeschlossen. Backend/Frontend gemeinsam veröffentlicht; öffentliche Abnahme erfolgreich |

## Schnittstellen und Grenzen

- REST kanonisch: `POST /api/v1/tools/{name}`; MCP: `/mcp`.
  `/v1/tools/...` ist nur ein lokaler Alias und wird vom aktuellen nginx
  nicht als API geroutet.
- `leistungen_suchen` und die gestoppten deutschen Fachwerkzeuge werden
  nicht als MCP-Tools weitergebaut. Für das bisherige Dashboard wird der
  alte REST-Suchpfad vorübergehend kompatibel gehalten.
- Neue Belege bestehen aus `citation` und `read` (Werkzeug + Argumente).
  Das Frontend muss diese anzeigen und darf keine Download-URLs erfinden.
- Private Werkzeuge sind ohne serverseitig geprüften Kontext gesperrt.
  Aktuell nur ein konfigurierbares synthetisches Testkonto mit Bearer-Token;
  Frontend-Personas / `X-Session-Id` sind keine Authentifizierung.
- Samuels aktuelles `prefill_form` speichert Entwürfe getrennt vom
  öffentlichen Index mit 24-Stunden-TTL. Ein zustandsloser anonymer
  Demo-Modus ist damit **noch nicht umgesetzt**. Nicht als solche Lösung
  darstellen und keine echten personenbezogenen Daten verwenden.
- Quellen / Index / Schlüssel gehören nicht in Git, auch nicht privat.
  Betriebskonfiguration ausschließlich serverseitig; `SV_MCP_ALLOWED_HOSTS`
  und weitere Variablen stehen in `.env.example`.
- Private Branch-Arbeit derzeit `codex/backend-ausbau`; die öffentlichen
  Entwurfs-PRs werden nicht mehr aktualisiert.

## Review-Befund zur Dokumentübernahme

Die unabhängige Prüfung fand einen unvollständigen Wertabgleich für
Geburtsdatum/Geschlecht aus Dokumentbelegen in Samuels Paket. Samuel hat den vollständigen Wertabgleich in `fix/exact-evidence-checks`
korrigiert; übernommen und mit Regressionstests geprüft. Private Abläufe
benötigen weiterhin eine eigene Abnahme. Produktive private Funktionen bleiben bis dahin
ohne konfigurierten Token gesperrt. Die Löschung wird mit laufenden
privaten Operationen über denselben Service-Lock serialisiert.

## Frontend live – bisheriger und aktueller Stand

Yahirs privater Branch `frontend/start`, Commit `4f42715`, wurde zunächst auf dem
Server isoliert gebaut und als Dashboard ausgeliefert. Gastansicht und
echte Suche nach Rehabilitation (5 Treffer mit PDF-Seite) im Browser
geprüft. Dieser bisherige Stand wurde inzwischen durch den neuen API-Adapter
und Backend 0.2.0 ersetzt; aktuelle Abnahme unten.

## Freigegebener Ausbau und parallele Abnahme

Markus hat am 5. November zusätzlich freigegeben:

- `POST /api/v1/frage`: optionale Felder `sprache`, `leichte_sprache`.
- Technische Tokenmessung pro Antwort; keine Frage-/Formularwerte im Log.
  Kosten nur mit belegten Preisen berechnen.
- Danach übernimmt Codex einen minimalen Azure-Agenten-Loop, maximal sechs
  öffentliche Tool-Aufrufe, mit Zeitrahmen bis zwei Stunden. Private Tools
  bleiben ausgeschlossen; Ablauf und echte Tokenzahlen als Demo-Beleg sichern.

Samuels neue Abstimmung: Embeddings Voyage `voyage-4-large`, 1024 Dimensionen;
Rückfall auf Stichwortsuche. Azure für LLM und optionale Dokumentverarbeitung.
Kein zweiter Embedding-Anbieter. Die frühere Azure-Embedding-Priorität wird
hierdurch ersetzt.

Download auf Server vollständig: 14.261 Dateien aus Formularen,
Leistungskatalogen, EKO und Rechtstexten. Build/Indexierung beendet,
öffentlicher Wechsel abgeschlossen. Samuels `fix/exact-evidence-checks` ist integriert.
Private Funktionen bleiben bis zu eigener Abnahme gesperrt.

API-Dokumentation ergänzt: konkrete Modell-/Backend-Endpunkte für Samuel,
serverseitige Variablennamen, klarer Live-Status und freigegebene nächste
Erweiterungen. Keine Zugangsschlüssel im Dokument.

## Deployment-Abnahme abgeschlossen

Index vollständig: Build `ed60482da47112c4`, 27.584 Abschnitte, 14.899
Voyage-Vektoren. Backend 0.2.0 nach Abnahme auf öffentlichem Port 8790 aktiv;
interne Vorschau 18791 vorher gestoppt (ein Qdrant-Prozess). Release-Updater
mit Installations-, Health- und Signalabbruchfällen geprüft und installiert;
isolierte venv pro Revision und atomarer Code-Verweis. Server bleibt auf
getestetem Commit `1d51175` festgelegt, Timer aktiv; kein beliebiger Push live.

Markus hat parallele Arbeit während des Wartens auf den Frontend-Adapter
bestätigt. Sprache/leichte Sprache und technische Tokenmessung sind umgesetzt,
die KI-Paraphrase ist von Originalzitaten getrennt und gekennzeichnet.
Der begrenzte öffentliche Agenten-Loop ist umgesetzt: maximal sechs
Tool-Versuche, vier Planungsrunden und 50 Sekunden Gesamtbudget; Default
`SV_AGENT_ENABLED=false`, in interner Vorschau eingeschaltet.
Echter Azure-Lauf: selbst gewählte `search_knowledge` und `read_law_section`,
belegte Antwort plus englische Erklärung, 7,91 Sekunden, vier Modellaufrufe,
10.906 gemessene Tokens. JSON-Beleg außerhalb von Git auf Server
`/var/lib/svagent/agent-run-20261105.json`. Keine Kosten ohne tatsächliche Preise.
Azure lehnt Root-`oneOf` in Funktionsschemata ab; Backend erzeugt deshalb eine
kompatible Schemaansicht. Der vollständige Knowledge-Vertrag validiert weiter
jeden Aufruf. Samuels `openai_tools()` hat dieselbe Root-Schema-Einschränkung;
der Backend-Adapter umgeht sie, ohne `knowledge/` zu ändern.

Yehors Adapter ist jetzt gepusht: `frontend/start` `b307bf8`, Umsetzung
`aa193d9`. Isolierter Build und Normalisierung echter Vorschauergebnisse
erfolgreich. Browserabnahme gegen interne Vorschau: echte Frage mit belegter
Antwort und §4-BPGG-Quellenkarte; „Mehr lesen“ lädt weiteren Gesetzestext.
`sprache`, `erklaerung`, Tokenzahlen und
`ablauf` werden von dieser UI noch nicht angezeigt. Frontend-Timeout 45s
und Ladehinweis 30s sind an das neue Gesamtbudget anzupassen (Yehor).

Bestehendes Plugin SV-Agent in aktiver Sitzung tatsächlich aufgerufen:
ÖGK-Rehabilitationstreffer mit Seiten 31 und 47. Noch alter öffentlicher
Toolname `leistungen_suchen`. Nach gemeinsamem Deploy Toolliste refreshen
und englische Tools im unabhängigen ChatGPT-Webchat prüfen. Details in
`docs/chatgpt-connector-readiness.md`.

Öffentliche Abnahme erfolgreich: Health 0.2.0 bereit, REST-Werkzeuge,
Statistik, echte Azure-Antwort, MCP mit 14 Tools und Suchaufruf; private
Aufrufe ohne Anmeldung 401. Im öffentlichen Browser echte Frage mit
belegter Antwort und §4-BPGG-Quellenkarte geprüft. JSON-Protokoll außerhalb
von Git lokal `.local/live-smoke-20261105.json`. Backend vor Push mit
145 bestandenen Tests unter Python 3.12 und 3.14 geprüft, jeweils ein
datenabhängiger Test übersprungen. Plugin-Refresh auf englische Werkzeuge
erfolgreich; unabhängiger ChatGPT-Webchat erfolgreich: echter
`search_knowledge`-Aufruf zu Pflegegeld mit zwei Originalquellen und
Leser-Verweisen. Keine privaten Werkzeuge oder Anmelderechte verwendet.
Frontend aktuell gebauter Commit `af8864b` (Korrektur des Degraded-Hinweises).

## Auswertung des laufenden Bestands

Samuels neuer Branch `feat/evaluation`, `a5738c3`, enthält 53 Szenarien
(42 Suche, sechs Leistungsbündel, fünf Dokumentprüfungen). Noch nicht integriert:
neuer Parserstand und Rankingänderungen brauchen zusammenpassenden neuen Index.
Der backendkompatible Export `knowledge/eval/testfragen.backend.yaml` wurde
über den bestehenden Backend-Runner und HTTP-Adapter gegen die öffentliche
REST-Suche ausgeführt: **14/14 = 100% bei Top6**, beide zusätzlichen Textbelege
korrekt; alle Antworten HTTP200, vertragsgültig, hybrid/partial=false.
Keine 53/53 oder medizinische Fangfragen-Abnahme daraus ableiten.
Artefakte außerhalb von Git `.local/evaluation-live-20261105.{json,yaml,txt}`.
Jeder Durchlauf erzeugt 14 reguläre anonyme Testeinträge; die Statistik enthält
auch interne Prüfungen und ist keine Anzahl tatsächlicher Endnutzer.

An Samuel weiterzugeben, ohne `knowledge/` eigenmächtig zu ändern:
`cli.py` behandelt fehlende Dokumente als SKIP ohne `problems`, greift beim
Formatieren aber auf diesen Schlüssel zu (KeyError). Negative Filterfälle
in `evaluation.py` können mit leerem/nicht indexiertem Bestand wegen `all([])`
bestehen. Beide Fälle unabhängig reproduziert; Korrektur vor Verwendung des
vollständigen neuen Runners erforderlich. Der bestehende Backend-Runner
prüft den Indexzustand bereits. Bestehenden exakten Belegfix beim späteren
Dreiwege-Merge erhalten, kein vollständiges Überschreiben von `knowledge/`.

## Nächste Integration

Yehors neue Korrekturen `frontend/start` `3d16bb4` sind geprüft und
veröffentlicht: Client-Zeitlimit 65 Sekunden, verbesserte Quellenleser und
Hinweise. Bekannte Restpunkte bleiben bei Yehor: Ladehinweis nennt noch
30 Sekunden; strukturierte Leser ignorieren `get_form.submission`, und bei
teilweise sichtbaren Sätzen können Wiederholungen bleiben. Kein neuer
Absturz oder Vertragsfehler im unabhängigen Review; isolierter Build grün.

Backend-Auswertung ist reproduzierbar ohne Indexzugriff ergänzt:
`python -m backend.evaluate --base-url https://svagent.markusstoeger.com
--fragen wissen/testfragen.yaml --top-k 6 --min-quote 1.0`.
Remote-Modus startet keine lokale App und öffnet keinen Qdrant-Client;
gültige Quellen und echte durchsuchte Indizes sind weiter Pflicht.
Samuels 14er-Export als Snapshot übernommen, kein Merge des neuen Parsers.
Echter CLI-Durchlauf auf Live-API erneut 14/14 bei Top6; JSON-Bericht
außerhalb Git `.local/evaluation-cli-20261105.json`. Remote-Fehler und
ungültige URLs werden ohne Zugangsdaten ausgegeben; unabhängiges Review
und elf Evaluationtests grün. Die Änderung betrifft den CLI-Runner,
der laufende Backend-Dienst bleibt auf der geprüften Revision `1d51175`.

## Zusammenführung unseres Backend-Branches nach main

Markus hat präzisiert: nur `codex/backend-ausbau` in das private `main`
übernehmen, keine zusätzlichen Frontend- oder Knowledge-Branches mergen.
Konfliktfreier Merge auf Basis des vorhandenen `main` (`afe9951`) und
unseres Backend-Stands (`444c7fc`). `knowledge/` und `frontend/` bleiben
gegenüber dem bisherigen `main` unverändert; dessen bereits bestehende
Samuel-Merges werden erhalten. Vollständige Tests des integrierten Stands:
158 bestanden unter Python 3.12 und 3.14, jeweils ein datenabhängiger Test
übersprungen. Unabhängiges Integrationsreview ohne blockierende Befunde.
Dieser Merge ist kein Deployment: der Server bleibt auf `1d51175`, das
Frontend auf dem separat geprüften Build. Vor einem späteren Deploy von
`main` den zu dessen Knowledge-Parser passenden Build/Index bereitstellen.

## Neue Demo-Priorität: Chat, Memory und Formulare ohne Login

Markus hat die Konto-/Passwortentscheidung ersetzt: keine Anmeldung für die Demo.
Backend-Arbeit auf `codex/demo-chat`, nur privates
Repo. Plan `docs/superpowers/plans/2026-11-05-demo-chat.md`, Entwurf unter specs/.
In Arbeit: getrennte zufällige Browser-Sitzung, löschbarer Chatverlauf,
echte Azure-Streaming-Erklärung neben geprüften Originalzitaten und Zugriff auf
bestehende Formular-/Upload-Funktionen mit fiktiven Demodaten. Kein automatisches
Ausfüllen privater Werte durch den öffentlichen Agenten, keine Einreichung.
Frontend bleibt bei Yehor; neue APIs zunächst lokal, Live-Stand bleibt stabil.

Backend lokal umgesetzt: Demo-Sitzungen mit Cookie/CSRF, 30 Tage absoluter
Ablauf, maximal 30 abgeschlossene Chatpaare, Löschung und isolierter Zugriff auf
vorhandene private REST-Werkzeuge. Kein Login-Code. Sitzungsabfragen ausschließlich
Stichwortsuche, Verlauf nur an Azure. Echte Streaming-Erklärung separat von
geprüften Zitaten; Abbruch/Fehler wird nicht als fertiger Verlauf gespeichert.
Realer Azure-SSE-Test: 76 Deltas, erstes nach 2,294s, insgesamt 2,432s,
363 gemessene Tokens. Lokaler Bibliothekstest prüft beide Zugangswege (Bearer
und Demo-Cookie), Upload/Extraktion, echte PDF-Felder, zweiten Browser und Löschung.
Vorläufiger Gesamttest: 227 bestanden, 1 übersprungen auf Python 3.12/3.14.
Unabhängiges Sicherheitsreview läuft. Noch kein Live-Wechsel; Yehor muss
Start-/Löschaktion, Chatverlauf, SSE-Verarbeitung/Stop und Formularprüfung anbinden.

Abschlussprüfung Demo-Backend: **231 bestanden, 1 datenabhängiger Test
übersprungen**, jeweils Python 3.12 und 3.14. Beide unabhängigen Reviews haben
die Korrekturen freigegeben: kein Hybrid-Rückfall bei ungültigem/gemischtem Cookie,
Knowledge-Fehlercodes erhalten, fehlgeschlagene Löschung wiederholbar und Abbruch
vor den SSE-Headers gibt die Sitzung frei. Cookie- und Generator-Cleanup sind
idempotent. Keine Änderungen an `knowledge/` oder `frontend/`. `.env.example`
und `docs/frontend-api.md` beschreiben Aktivierung und genaue SSE-/CSRF-Schnittstelle.
Yehors aktuelles `frontend/start` `6ca9dfe` zeigt Sprache, Erklärung und Ablauf,
verwendet aber weiterhin JSON `/frage`; Demo-Sitzung/Memory/SSE noch nicht angebunden.
Nur unser Demo-Backend nach privatem `main`; kein gleichzeitiges Live-Deployment.

## LangChain chatbot migration

Markus requests LangChain for the chatbot. In progress on codex/langchain-chat
in isolated existing worktree. Use LangChain model/message/tool interfaces and
LangGraph for the bounded public agent workflow. Existing Azure HTTP/SSE strict
transport, quote validation, DemoStore/session/CSRF and tool contracts remain
application safeguards. External LangSmith tracing disabled even when environment
variables enable it. No Knowledge/Frontend edits or simultaneous live deployment.
Plan docs/superpowers/plans/2026-11-05-langchain.md; current API contracts unchanged.

LangChain-Migration lokal fertig: BaseChatModel für alle Chat-Completion-/Stream-
Aufrufe, Typed Messages/trim_messages für abgeschlossene Historie, StructuredTool
für validierte öffentliche Ausführung, echter LangGraph mit plan/tools/fallback/
finish statt handgeschriebener Rundenschleife. Grenzen und API unverändert.
Keine Framework-Checkpoints/Modellcaches, LangSmith-Tracing explizit aus. Review
fand LC_OUTPUT_VERSION=v1-Textblock-Inkompatibilität; Factory pinnt v0 und die
Regression ist grün. Neue Abhängigkeiten exakt gesperrt, bestehende Pins erhalten.
Gesamttest: **245 bestanden, 1 übersprungen** unter Python 3.12 und 3.14;
saubere Neuinstallation des Locks und beider Pakete ebenfalls vollständig grün.
Echte Azure-Verbindung über LangChain: Completion + Stream, 7 Textdeltas, erstes
nach 0,687s, 95 gemessene Tokens für beide Anfragen. Kein vollständiger RAG-Benchmark.
Technische Doku docs/chatbot-architecture.md; Frontend-/Knowledge-Dateien unverändert.
Unabhängiges Modell-/Graph-Review freigegeben: öffentliche Grenzen, Abbruch,
Zustandsisolation und unterbundene Trace-/Cache-Speicherung geprüft. Nur unsere
Änderungen nach privatem main; kein gleichzeitiges Live-Deployment.


## Samuels Chat-Oberfläche öffentlich geprüft

Markus hat den gewünschten Branch `feat/chat-ui` genannt: Samuel-Commit
`45df3dfc700b0675ec8c1e7f8f4ea5a56cbaa180`, auf Basis `66d0f60`.
Dieser Frontend-Build ersetzt öffentlich den zuvor veröffentlichten
Yehor-Build `12f26cc`. Keine Zusammenführung der Frontend-Branches nach main.
Lokaler und Server-Build grün; veröffentlichter JS-Hash entspricht dem lokal
geprüften Bundle. Browserabnahme öffentlich als Gast: echte Pflegegeldfrage,
belegte Antwort und zwei aufklappbare Quellen. Quellenleser lokal gegen
Live-Backend zusätzlich geprüft. Backend bleibt auf `1d51175`.
Rückweg: `/etc/svagent/backups/20261105T191042Z-frontend/frontend.link`.

Offene Integration in Samuels UI: SSE, Backend-Memory, Dokumentupload und
Formulare; Chats derzeit nur localStorage, jede Frage einzeln an JSON `/frage`.
Sprache/leichte Sprache, `erklaerung` und `ablauf` aus Yehors neuerem Branch
werden hier noch nicht angeboten. Review ohne nachgewiesenen Deploy-Blocker
gegen den aktuellen Dienst. An Samuel/Yehor zu geben: parallele Tabs können
beim Speichern gelöschte Chats wiederherstellen; Demo-Namensauswahl ist kein
Serverkonto, Abmelden löscht den lokalen Verlauf nicht. Nur fiktive Demodaten.


## Freigegebenes Demo-Backend-Deployment

Markus hat das öffentliche Deployment von Demo-Sitzung, Streaming und Memory
bestätigt. Zielrevision `2bed597` aus privatem main; Frontend bleibt separat
Samuels `feat/chat-ui` (`45df3df`). Vollständige Suite erneut lokal grün:
245 bestanden, 1 datenabhängiger Test übersprungen. Isolierter Release und
passender Parser-4-Index auf dem Server aufgebaut; interne und öffentliche
synthetische End-to-End-Abnahme erfolgreich abgeschlossen. Kein Frontend-Umbau
im Rahmen dieses Deployments. Demo-Datenbank außerhalb von Releases/Index,
TLS-Cookie/CSRF, ein Prozess pro eingebettetem Qdrant; koordinierter Rückweg.


Demo-Backend öffentlich aktiv: `2bed597`, Index `4fae6ac7a758ae17`, Parser 4,
27.584 Abschnitte/14.899 Voyage-Vektoren. `/health.demo_enabled=true`;
alle neuen Demo-/Chat-Endpunkte in öffentlichem OpenAPI verfügbar. Öffentliche
HTTPS-Abnahme: 154/187 echte Textdeltas in zwei belegten Antworten, erste
Statusereignisse nach 0,005/0,003 Sekunden; Erklärungen beginnen nach
6,891/8,499 Sekunden. Drei gespeicherte Chatpaare nach medizinischer Grenzfrage;
Grenzfrage ohne Modellaufruf und ohne Belege abgewiesen. Verlauf nach Reload,
zwei Sitzungen, CSRF-Abweisung, synthetischer PDF-Upload/Extraktion, echtes
Formularfeld Fam.Name im PDF-Entwurf, fremder Zugriff und Löschung geprüft.
Ein früherer Abnahmelauf wurde zurückgerollt, weil der Test eine erlaubte
nicht_belegt-Antwort auf eine Rückfrage fälschlich als technischen Fehler wertete;
Kriterium nach Vertragsprüfung korrigiert. Kein Nachweis, dass jede beliebige
Rückfrage inhaltlich gelöst wird. Produktionslimit nach Markus’ Freigabe auf
30 Azure-Modellaufrufe/Minute angehoben. Dienst und Update-Timer aktiv,
Vorschau gestoppt; exakte Release-Revision weiter festgelegt.
Rückweg: `/etc/svagent/backups/20261105T193322Z-demo-release` enthält den
bisherigen Code-Verweis, Revision und geschützte Konfiguration. Abnahmebericht
ohne Credentials außerhalb Git lokal `.local/demo-live-smoke-2bed597.json`.
Frontend bleibt `45df3df`: Sitzung/CSRF, SSE, Verlauf und Upload-/Formular-UI
müssen durch Samuel/Yehor angebunden werden. Keine Frontend- oder Knowledge-
Dateien in diesem Deployment verändert.

Nach dem Wechsel erneut auf öffentlicher REST-Suche: 14/14 erwartete Quellen
bei Top6, keine technischen Fehler. Bestehender cookie-freier JSON-Chat
`/frage` zusätzlich mit belegter Antwort und zwei Quellen geprüft.


## Gesprächsstil und PR-Workflow

Markus meldet erzeugte Überschriften „Ungeprüfte KI-Paraphrase“ / „Originalzitate“
und Metasprache statt einer direkten Antwort. Im echten Azure-Lauf mit dem
synthetischen Angehörigenpflege-Szenario reproduziert. Backend-Promptkorrektur
auf `codex/chat-wording`: direkte Sie-Ansprache ohne erzeugte Überschriften oder
wiederholte Zitatlisten, passende belegte Optionen und nächste Schritte,
Geltungsbereich/Region/Pflegestufe erhalten. Keine API-/Knowledge-/Frontendänderung.
Echte isolierte Vorschau: Angehörigenpflege mit ausdrücklich Wiener Angebot
und englischer Reha-Formularfall ohne die gemeldeten Textmuster. Herkunftshinweis
in den Metadaten und unveränderte Originalbelege bleiben erhalten. Modelltexte
bleiben probabilistisch; keine umfassende fachliche Freigabe. Suite 245 bestanden,
1 datenabhängiger Test übersprungen; unabhängiges Review ohne Blocker.
PR vor Zusammenführung, Push/Merge/Deployment einzeln kommunizieren.

Samuels Streaming-Frontend `a124009` ist durch PR #5 in `main` (`b13357b`),
öffentlich weiterhin Frontend `45df3df`. Separater Frontend-Deploy vorerst offen:
Reproduzierter Fehler in `frontend/src/api/sitzung.js` beim Löschen mit veraltetem
CSRF nach Reload in zweitem Tab: DELETE 403 wird beim Abmelden ignoriert und
Backend-Verlauf bleibt bestehen. Samuel soll CSRF erneuern, DELETE einmal
wiederholen und endgültige Fehler sichtbar behandeln. Reproduktion mit zwei
Instanzen des unveränderten Frontend-Moduls gegen vertragsgetreuen Mock;
kein vollständiger Browsernachweis. Nicht stillschweigend in Backend-PR fixen.

## Chat-Abnahme: Pflegebedarf und Dokument-Rückfrage

Markus priorisiert den normalen Chat; den separaten Fehler beim Abmelden
vorerst zurückstellen. Keine Frontend-Korrektur durch Codex in diesem Schritt.
Die öffentliche Version bleibt bis zum geprüften Wechsel Backend `2bed597`,
Frontend `45df3df`; PR #6 (`6a2ce04`) ist gemergt, aber noch nicht live.

In der neuen Streaming-Oberfläche wurden beide gewünschten Fragen reproduziert:
Pflegebedarf der Mutter und danach „Welche Dokumente gibt es dazu.“. Ursache:
ungültige Modellzitate verwarfen die gesamte Antwort; die Kontextauflösung
verwechselte vorhandene Dokumente mit benötigten Nachweisen, und der Adapter
verwarf Formularnamen/Beilagen aus dem öffentlichen Katalog.

Korrektur auf `codex/quote-retry`: genau ein neuer Auswahlversuch bei ungültigem
Zitat/Quellenverweis, weiterhin exakte Prüfung, gemeinsame Aufrufgrenze und
Zeitlimit. Kontextauflösung erhält die Frageart. Öffentliche Formularmetadaten
werden mit vollständigen Bedingungen und echten get_form-Leseverweisen als
Formularkatalog ausgewiesen; keine privaten Werte oder erfundenen PDF-Links.
283 Tests bestanden, 1 datenabhängiger Test übersprungen. Echter Azure-Test
in isolierter Server-Vorschau: beide Antworten belegt; Rückfrage nennt
Pflegegeldantrag und Beilagen. Öffentlicher Deploy und Browserabnahme folgen
erst nach PR/CI. Kein allgemeiner Nachweis fachlicher Vollständigkeit.

### Öffentliche Browserabnahme abgeschlossen

PR #7 nach erfolgreicher CI unter Python 3.12/3.14 gemergt. Öffentlich aktiv:
Backend und Frontend aus `5bcffcfc41f9110de41d1e1cf2049407119a4f18`,
https://svagent.markusstoeger.com/. Damit ist auch Samuels neues
Streaming-Frontend aus PR #5 veröffentlicht. Passender bestehender Parser-4-
Index unverändert, keine Neuindexierung und keine neue API-Form.

Im echten Browser auf der öffentlichen Domain, gleicher Chat:
1. Exakte Frage nach der Mutter, die nicht mehr alleine leben kann: belegte,
   gestreamte Antwort mit Betreuung zu Hause, betreuten Wohnformen und Pflegegeld;
   Wiener Geltungsbereich ausdrücklich markiert, Rückfrage nach Bundesland.
2. „Welche dokumente gibt es dazu.“: belegte Antwort mit Pflegegeldantrag und
   FSW-Antrag/Beilage, jeweils mit Quellenverweisen und regionalem Vorbehalt.
Keine erzeugte Überschrift „Ungeprüfte KI-Paraphrase“ in diesen Antworten.

**Offen und Samuel zugeordnet (Markus ausdrücklich bestätigt):** „Mehr lesen“
erhält bei aktiver Demo-Sitzung HTTP 403, da `frontend/src/api.js` für den
öffentlichen POST-Leseaufruf kein `X-CSRF-Token` mitsendet. Gleiches get_form
mit korrektem Sitzungstoken öffentlich HTTP 200 samt vollständiger Beschreibung.
Samuel soll den bestehenden Sitzungsadapter für diese API-Aufrufe verwenden;
Token nur im Speicher, bei veraltetem Token einmal erneuern. Keine Umgehung
der Backend-Prüfung. Codex hat keine Frontend-Datei geändert. Der separat
bekannte Abmeldefehler bleibt ebenfalls auf Markus' Wunsch zurückgestellt.
Der Chat-Deploy wurde nach erfolgreicher Zwei-Fragen-Abnahme beibehalten;
die Quellenleser-Prüfung ist ausdrücklich nicht erfolgreich abgeschlossen.

Rückweg für beide Builds und geschützte Konfiguration:
`/etc/svagent/backups/20261105T203046Z-chat-dialogue`.
Browsernachweis lokal außerhalb Git: `.local/care-dialogue-live-5bcffcf.png`;
403-Befund separat `.local/care-dialogue-live-source-reader-403.png`.

## Doppelte Zitatblöcke in der Chatansicht entfernen

Markus beauftragt ausdrücklich die Entfernung des sichtbaren Blocks
„In den Unterlagen steht“ unter der normalen Chatantwort. Kleine isolierte
Frontend-Korrektur: Erklärung einmal anzeigen/kopieren, keine zusätzlich
gerenderten Rohzitate während oder nach dem Streaming. Quellenverweise und
aufklappbare Originalbelege bleiben erhalten; Nichtwissen-Antworten ohne
Erklärung bleiben sichtbar. Quellenleser/CSRF und Abmelden bleiben Samuel
zugeordnet und werden hier nicht verändert. Stand zunächst lokal, Deploy folgt.

Pflegegeld-PDF auf öffentlichem Backend erneut mit synthetischem Nachnamen
geprüft: prefill_form HTTP 200, PDF-Download HTTP 200, echtes Feld Fam.Name
enthält den Testwert. Sitzung/Entwurf danach gelöscht. Aktuelle Chatoberfläche
besitzt noch keinen Formularbestätigungs-/Downloadablauf; kein automatisches
Ausfüllen, Unterschreiben oder Einreichen durch den öffentlichen Chatagenten.

PR #10 gemergt, Frontend `2002bac9c2b0763ccfc3bda8a5bb2ad6e78fe440`
öffentlich deployed; Backend bleibt `5bcffcf`. Beide vorhandenen Pflege-/
Dokumenten-Antworten im öffentlichen Browser nach Reload erneut geöffnet:
keine zusätzlichen Rohzitatblöcke, Quellenchips und zugeklappte Quellenlisten
weiter vorhanden. Lokaler Build und Review grün, 283 Tests bestanden/1 übersprungen.
Rückweg: `/etc/svagent/backups/20261105T204203Z-chat-clean-frontend/frontend.link`.
Browsernachweis außerhalb Git: `.local/chat-clean-public-2002bac.png`.

Markus weist den fehlenden Formularablauf ausdrücklich Samuel zu: vorhandene
Vorlage/Felder lesen, synthetische Angaben anzeigen und bestätigen lassen,
prefill_form aufrufen, fehlende/bestätigungsbedürftige/abgelehnte Werte zeigen,
PDF-Entwurf über den Sitzungs-Cookie herunterladen. Kein neuer Backend-Endpunkt
erforderlich. Übergabe als Nachricht für Markus vorbereiten; nicht selbst senden.

## Neue Freigabe: Codex übernimmt Formular- und Upload-Oberfläche

Markus hat nach Rücksprache mit Samuel die Umsetzung direkt an Codex übertragen,
einschließlich Upload etwa eines synthetischen Befunds. Arbeit auf
`codex/forms-and-uploads`, Basis `d87bd75` mit Samuels gemergtem Quellenleser-Fix.
Private Upload-/Formular-API unverändert. Geplanter Ablauf: Dokument hochladen,
erkannte Angaben samt Beleg prüfen, Felder explizit bestätigen, PDF-Entwurf laden.
Keine automatische Einreichung/Unterschrift und keine echten Patientendaten in
der öffentlichen synthetischen Demo. Noch nicht implementiert/deployed.
Design und Abnahmeplan: docs/superpowers/specs/2026-11-05-forms-uploads-design.md
und docs/superpowers/plans/2026-11-05-forms-uploads.md.

Samuels neuer Rückfrage-/Schnellantwort-Stand aus PR #9 und Quellenleser-Fix aus
PR #11 sind inzwischen gemeinsam öffentlich: Backend/Frontend `7209b23`.
293 Tests bestanden/1 übersprungen, CI Python 3.12/3.14 und Frontend-Build grün.
Öffentlich im Browser geprüft: Lebenslage -> Rückfrage -> Schnellantwort Pflegegeld
-> belegte Antwort/Folgefragen; Mehr lesen lädt echte Formularabschnitte ohne403.
Rückweg: `/etc/svagent/backups/20261105T210212Z-chat-dialogue`.
Unsere Upload-/Formulararbeit bleibt davon getrennt und noch nicht live.

Upload-/Formularoberfläche jetzt lokal implementiert und im echten Browser gegen
Live-API geprüft: synthetischer PDF-Upload, Fakten mit Seite/Originaltext,
individuelle Übernahme von Name/Geburtsdatum, Bestätigung, echter PVA-PDF-Download;
Fam.Name/Vorname/Geburtsdatum im heruntergeladenen PDF korrekt. Bearbeiten entfernt
Bestätigung und früheren Download. Smartphonebreite390px ohne horizontalen Überlauf
visuell geprüft. Direkte Bitte „ja kannst du mir den antrag ausfüllen?“ öffnet
denselben Formular-Arbeitsbereich und zeigt keinen Nichtbelegt-Zustand.
Informationsfragen/Negation bleiben beim Chat; keine privaten Schreibtools im Agenten.

Markus hat zusätzlich die kleine Knowledge-Fotokorrektur ausdrücklich freigegeben:
Azure lieferte für ein lesbares Testbild eine Ablehnung statt OCR; diese wurde zuvor
als ready gespeichert. Strukturierte Transkription, vollständiger Abschluss,
Ablehnungs-/Leer-/Ungültigkeitsprüfung und Failed-Status mit Regressionen ergänzt.
Echter isolierter Azure-Lauf der neuen Implementierung:8 belegte Fakten aus dem
synthetischen PNG (einschließlich Identität), ohne Produktionspatch. Alte Uploads
werden nicht nachträglich verarbeitet; nach Deploy neu hochladen.
Geburtsjahr-Sonderfeld des Rehaformulars gezielt korrigiert; Formate der sieben
verfügbaren Vorlagen anhand tatsächlicher öffentlicher Metadaten geprüft.
32 Node-Tests grün,311 Python-Tests grün/1 übersprungen; finaler Build/PR/Deploy
und öffentliche Browserabnahme der Erweiterung noch offen.

### Uploads und Formularentwürfe öffentlich abgenommen

PR #14 nach grüner CI gemergt. Backend und Frontend auf der öffentlichen Domain
https://svagent.markusstoeger.com/ sind jetzt gemeinsam auf
`4c985d07e04ea068fc08f9c3bc6224922248c059` aktiv. Die zuvor lokal geprüfte
Upload-/Formularoberfläche und die gesondert freigegebene Knowledge-Fotokorrektur
sind damit veröffentlicht. 32 Node-Tests bestanden, 311 Python-Tests bestanden/
ein datenabhängiger Test übersprungen; Frontend-Build grün.

Echte öffentliche Browserabnahme: frischer synthetischer PNG-Upload mit
erkannten Fakten samt Seite/Originaltext. Die direkte Bitte
„ja kannst du mir den antrag ausfüllen?“ öffnet den PVA-Arbeitsbereich. Einzelne
Identitätsangaben einschließlich Geburtsdatum übernommen, alle ausdrücklich
eingetragenen Werte geprüft und bestätigt, Entwurf erstellt
und PDF heruntergeladen. Mit pypdf im tatsächlichen Download geprüft:
`Fam.Name=Muster`, `Vorname=Erna`, `Geburtsdatum=02.05.1940` aus dem synthetischen
Beispiel. Sechs Pflichtangaben wurden absichtlich ausgelassen und klar als
fehlend angezeigt; der herunterladbare Entwurf blieb als unvollständig markiert.

Metadaten aller sieben verfügbaren Formulare geprüft; der vollständige Ablauf
bis zum heruntergeladenen und ausgelesenen PDF ist **nur für PVA Pflegegeld**
abgenommen. Keine automatische Einreichung, Unterschrift oder allgemeine
fachliche Vollständigkeitszusage. Alte Foto-Uploads mit Ablehnung/leerer
Extraktion werden nicht rückwirkend verarbeitet und müssen neu hochgeladen
werden.

Aktivierungs-Guard bestätigte
`PUBLIC_FORMS_UPLOAD_ACCEPTED 4c985d07e04ea068fc08f9c3bc6224922248c059` und endete mit Exitcode 0.
Aktive Revision und Frontend-Verweis stimmen überein; öffentlicher Health bereit,
Dienst und Update-Timer aktiv. Bestehender Parser/Index unverändert, keine
Neuindexierung oder API-/Umgebungsänderung. Rückweg für Backend, Frontend und
geschützte Konfiguration:
`/etc/svagent/backups/20261105T213558Z-forms-upload-release`.

## Erledigt: Leistungswahl und nächster Schritt bei „Hilfe im Alltag“ (6. November)

Gefunden beim lokalen Test des Schrittplans (5. November). Verlauf: „Meine
Mutter braucht Hilfe im Alltag“ → Rückfrage „Hilfe zu Hause“ → Bundesland
„Das weiß ich nicht“. Der Agent landete bei der **medizinischen
Hauskrankenpflege**; die Antwort sagt selbst, dass diese keine Grundpflege
und keine Haushaltshilfe umfasst. Für Hilfe im Alltag passt meist das
**Pflegegeld** (bzw. regionale mobile Dienste) besser.

- Planer (`backend/planner.py`) und Agent (`backend/agent.py`): „Hilfe im
  Alltag / zu Hause“ zuerst auf Pflegegeld und Unterstützung im Alltag
  ausrichten; Hauskrankenpflege nur, wenn medizinische Pflege gemeint ist.
- Erst mit mehreren echten Testgesprächen abnehmen (gleicher Verlauf,
  Varianten mit Spital-Entlassung und mit Bundesland).
- Status: **umgesetzt** (6. November), mit echten Testgesprächen abgenommen:
  gleicher Verlauf mit „Hilfe zu Hause“ und „Steiermark“ → Pflegegeld mit
  Antragsweg und Schrittplan, kein Wiener Angebot für die Steiermark;
  „Wundversorgung nach dem Spital“ → weiterhin Hauskrankenpflege mit
  „Die Ärztin bzw. der Arzt ordnet … an“.
- Umsetzung: Planer-Optionen und suchfrage trennen Alltagshilfe von
  medizinischer Pflege, eine geschilderte Hilfslage gilt als `ablauf`; der
  Agent liest die Leistungskarte hinter dem ersten Katalog-Suchtreffer
  (`get_benefit`, ohne Modellaufruf), damit „Zum Antrag“ als Beleg vorliegt;
  Auswahl und Erklärung nennen den belegten nächsten Schritt; ein aus
  mehreren Kartenzeilen zusammengesetztes Zitat wird in exakte Einzelzitate
  geteilt statt verworfen (spart die zweite Auswahl unter dem Aufruflimit).
- Offen: Für die Steiermark (und alle Länder außer Wien) gibt es keine
  regionale Quelle zu mobilen Diensten; das braucht einen neuen
  Katalogeintrag mit Quelle.

Im selben Branch umgesetzt (noch nicht deployed): Leistungskatalog-Einträge
sind vollständig zitierbar (Voraussetzungen, Zuständigkeit, Antragsweg,
benötigte Unterlagen), sodass „Welche Unterlagen brauche ich?“ aus dem
Katalog belegt werden kann; Agent-Grenzen auf 20 Planungsrunden und 24
Werkzeugaufrufe angehoben.
