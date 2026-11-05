# Gemeinsame Aufgabenliste — Team ukat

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
| 4 | Retrieval-Auswertung | Codex + Samuel | Runner gegen `search_knowledge`, YAML mit erwarteten Zitaten und optionalem Textbeleg. Leerer/fehlender Index ist ein Fehler. Starterfragen noch fachlich von Samuel zu bestätigen; keine echte Trefferquote behauptet |
| 5 | Azure `/api/v1/frage` | Codex | Vollbestand in interner Vorschau echt geprüft; zusätzliche getrennte KI-Erklärung und öffentlicher Tool-Loop ebenfalls echt erfolgreich. Öffentlicher Wechsel in Abnahme |
| 6 | Embedding-Anbieter | Samuel | Abgestimmt: Voyage voyage-4-large/1024, Stichwort-Rückfall. Azure nur LLM/Dokumentverarbeitung; kein zweiter Embedding-Anbieter |
| 7 | Formulare anbinden | Codex | Lokal geprüft: private Tool-Aufrufe, Upload, Auswertung, PDF-Download und Sitzungs-Löschung. Kontokontext serverseitig; keine allgemeine Benutzeranmeldung |
| 8 | Installation / API-Dokumentation | Codex | Lockdatei, Docker, `.env.example`, OpenAPI und Frontend-Vertrag ergänzt; isolierter Release-Updater mit Fehler-/Rollbacktests und Review bereit |
| 9 | Privates Deployment übernehmen | Codex + Samuel | Privater Read-only Remote, Sicherungen, vollständiger Download und Index abgeschlossen. Neue interne Vorschau grün; öffentliche Abnahme gemeinsam mit Frontend läuft |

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

## Frontend live

Yahirs privater Branch `frontend/start`, Commit `4f42715`, wurde auf dem
Server isoliert gebaut und als Dashboard ausgeliefert. Gastansicht und
echte Suche nach Rehabilitation (5 Treffer mit PDF-Seite) im Browser
geprüft. Das Backend bleibt Version 0.1.0 mit 61 PDF-Seiten. Neue
Tool-/Azure-Quellenformate und Health-Felder müssen von Yahir anhand
`docs/frontend-api.md` angepasst werden.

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
noch kein Live-Wechsel. Samuels `fix/exact-evidence-checks` ist integriert.
Private Funktionen bleiben bis zu eigener Abnahme gesperrt.

API-Dokumentation ergänzt: konkrete Modell-/Backend-Endpunkte für Samuel,
serverseitige Variablennamen, klarer Live-Status und freigegebene nächste
Erweiterungen. Keine Zugangsschlüssel im Dokument.

## Deployment-Abnahme in Arbeit

Index vollständig: Build `ed60482da47112c4`, 27.584 Abschnitte, 14.899
Voyage-Vektoren. Neues Backend auf internem Vorschau-Port 18791; der
öffentliche Dienst bleibt bis zum geprüften Wechsel unverändert. Der
Release-Updater wird vor Aktivierung mit Installations-, Health- und
Signalabbruchfällen geprüft; isolierte venv pro Revision und atomarer
Code-Verweis statt Änderungen an der laufenden Installation.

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
