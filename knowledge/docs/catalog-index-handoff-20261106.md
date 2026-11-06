# Katalog und Parser-5-Index: Übergabe an Claude

Stand 6. November 2026. **Lokal gebaut und geprüft; nicht von Codex deployed.**
Codebasis `KIChallenge/ukat`, Ausgangsstand `ddb0ca7`; alle Änderungen per PR.
Claude merged und übernimmt allein Server/Deployment über den Mac-Relay.
Ein Code-Merge allein aktiviert diesen Index noch nicht.

## Ergebnis und Grenzen

- 20 statt 13 Katalogeinträge. Neu: `kinderimpfprogramm`,
  `gesundheitsfoerderung_bewegung`, `pflegeberatung`, `angehoerigenbonus`,
  `ersatzpflege`, `pflegekarenz`, `betreuung_24_stunden`.
- Pflegegeld-Stufenbeträge 2026 mit explizitem Verordnungsbeleg ergänzt.
  Der frühere Hinweis „Beträge nicht im Bestand“ war falsch und ist entfernt.
- Parser 5 erhält Text in XML-`schlussteil` nach Aufzählungen. Dadurch sind
  etwa die Verhinderungsgründe Krankheit/Urlaub in §21a BPGG wieder lesbar.
  Dieser Parserstand und der neue Katalog wurden zusammen vollständig gebaut.
- Build-ID `857e341955282ed7`, Collection
  `sv_knowledge__voyage-4-large-1024__857e341955`, Alias `sv_knowledge`.
- 27.698 Chunks, 14.979 Dense-Vektoren; Voyage `voyage-4-large`, 1024 Dimensionen.
  Der vollständige Download wurde gegen das bestehende Manifest geprüft:
  14.261 Dateien, keine fehlenden Dateien/Größenabweichungen.
- 18/18 gezielte Fälle mit hybrider Suche, 18/18 rein mit Stichwortsuche,
  Top6; die erste erwartete Quelle jeweils auf Rang1. Sieben reine Katalog-
  Bündelfälle scheiterten vor der Ergänzung und bestehen danach.
  Das misst Retrieval/Trägerfilter, nicht die Qualität generierter Antworten.
- Gesamtprüfung: 1.023 Tests bestanden, ein datenabhängiger Test übersprungen.
- Acht betroffene Leistungen in beiden `get_benefit`-Ansichten und 17
  unterschiedliche Quellenlese-Verweise geprüft; SQLite-Integrität und
  Übereinstimmung von Build-/Indexzustand bestätigt.

### Quellen, die die Ergänzungen tragen

| Thema | Vorhandener UC1-Beleg |
|---|---|
| Kinderimpfangebot | `oegk_serviceratgeber_2026`, PDF17 / gedruckt32–33: kostenloses Kinderangebot im Kontext österreichweiter Impfprogramme |
| Erwachsenenbewegung | derselbe Ratgeber PDF12,14,17,18: regionale Auskunft; Bewusst leben+; Trittsicher&aktiv ab65; kostenloser Rückenkurs ab18 mit den genannten Voraussetzungen, Online-Angebote |
| Pflegeberatung | registriertes Formular `pva_pflegegeld`, PDF4: kostenlose Beratung zu Hause durch Pflegefachkraft, Zustimmung zur Datenweiterleitung; kein allgemeiner PVA-Zuständigkeitsnachweis |
| Angehörigenbonus | BPGG §§21g/21h; Anpassungsverordnung2026, ART3 §2: 134,30€/Monat; beim Weg nach21h Netto-Jahresdurchschnittseinkommen bis1.710,90€/Monat |
| Ersatzpflege | BPGG §21a, inklusive wiederhergestelltem Aufzählungsnachsatz; §21e Abs7 |
| Pflegekarenzgeld | BPGG §§21c/21d/21e; keine erfundenen zusätzlichen arbeitsrechtlichen Details |
| 24-h-Betreuung | BPGG §21b: Förderrahmen und Voraussetzungen, kein erfundener Förderbetrag oder Antragskanal |
| Pflegegeld2026 | `Aufwertung_und_Anpassung_nach_ASVG,_GSVG,_BSVG,_B-KUVG,_BPGG_fuer_2026`, `ART`, Nummer`3`, §1: Stufen1–7 monatlich206,20/380,30/592,60/888,50/1.206,90/1.685,40/2.214,80€ |

**Nicht über den Bestand hinaus ergänzen:** Der Ratgeber beschränkt das
Kinderangebot nicht auf ÖGK-Versicherte; der neue Katalog hat deshalb
`regions: [at]`, `insurers: []` und wird auch für SVS/BVAEB gefunden.
Die stärkere Aussage „alle Kinder unabhängig vom Versicherungsstatus“ ist
im UC1-Bestand aber nicht ausdrücklich belegt. Impfplan, Impfstellen,
„Bewegt im Park“, aktuelle Wiener Kursorte/Termine und vollständige weitere
Förderrichtlinien bleiben ausdrücklich unbekannt. Für Schulangebote wurden
keine Erwachsenen-Kurse behauptet. Keine Anspruchszusage im Einzelfall.

Backend-Trägerhinweise, Rückfragen, Formulareinreichung und Frontend sind in
diesem PR unverändert. Insbesondere ist eine zusätzliche pauschale ÖGK-
Beschränkung aus `backend/traeger.py` kein Nachweis gegen das Kinderangebot;
eine notwendige Backend-Korrektur liegt separat bei dessen Bearbeiter.

## Welches Artefakt muss übertragen werden?

Auf Markus' Mac, **außerhalb Git**:

```text
/Users/markusstoeger/projekte/ukat/.local/catalog-index-20261106/sv-index-857e341955282ed7.tar.gz
/Users/markusstoeger/projekte/ukat/.local/catalog-index-20261106/sv-index-857e341955282ed7.tar.gz.sha256
```

Archivgröße: 98.187.478 Bytes. SHA256:

```text
97503ed2b1864ab6b339c758f07873daa59910ae28e672655be016e2cf916041
```

Das Archiv entpackt nach `sv-index-857e341955282ed7/` und enthält gemeinsam:

```text
knowledge.sqlite       # neue öffentliche Quellen/Katalog/FTS-Metadaten
qdrant/                # ausschließlich neue öffentliche Collection + Alias
forms/                 # alle sieben leeren, zum Build passenden PDF-Vorlagen
index-state.json       # passender Build-/Collection-/Vektorstand
law-tiers.tsv          # Klassifikation der Rechtsquellen
manifest.json          # Dateigrößen/SHA256, Versionen, Katalog-/Vertrags-Hashes
reports/               # gezielte Retrieval-/Quellen-/Staging-Prüfung
```

Kein Schlüssel, keine Benutzer-/Sitzungsdatenbank, keine privaten Dokumente,
kein privater Vektorindex. `embeddings.sqlite` ist ein separater lokaler Cache
und nicht nötig, um dieses fertige Artefakt zu betreiben. Die bisherigen
`SV_DATA_DIR`-Quelldateien bleiben am Server erhalten. Die Daten nicht ins
Repository committen und nicht als öffentliches Release-Asset hochladen.

## Übernahme ausschließlich durch Claude

Die folgenden Schritte sind eine Übergabeanleitung, keine von Codex
ausgeführten Serveraktionen. Die aktive Dienstkonfiguration wurde dafür
nicht vom Server ausgelesen; Claude setzt die tatsächlichen bisherigen
Indexpfade aus seiner Session ein. Historische Pfade in `docs/betrieb.md`
sind keine Bestätigung des heutigen Betriebsstands.

1. PR prüfen/mergen und den Mac-Relay den Code mit Parser5 und
   `knowledge/scripts/stage_public_index.py` übernehmen lassen. Installierte
   Pakete gemäß Lockfile, insbesondere `qdrant-client==1.18.0`. Automatische
   Codewechsel während des manuellen Indexwechsels koordinieren.
2. Archiv und SHA-Datei vom Mac nach `srv676018:/tmp/` kopieren. Auf dem Server
   in `/tmp` `sha256sum -c sv-index-857e341955282ed7.tar.gz.sha256` ausführen.
   Nach erfolgreicher Prüfung in ein frisches Verzeichnis entpacken, etwa
   `/var/lib/svagent/import-20261106/`; Quelle für den Helper ist dann
   `/var/lib/svagent/import-20261106/sv-index-857e341955282ed7`.
3. Aktuelle Dienst-Environment, effektive Indexpfade, Build-ID und bisherigen
   öffentlichen Collection-Namen sichern. Den **effektiv aufgelösten** privaten
   DB-Pfad feststellen: bei ungesetztem `SV_PRIVATE_DB` ist dies bisher
   `SV_VAR_DIR/private.sqlite`. Diesen bisherigen absoluten Pfad vor dem Wechsel
   ausdrücklich als `SV_PRIVATE_DB` fixieren; bloßes Unverändertlassen einer
   ungesetzten Variable würde den Default verschieben. Vor einer konsistenten
   Kopie den svagent-Dienst stoppen und seine Freigabe des Embedded-Qdrant-
   Locks abwarten. Keine Live-Dateien überkopieren. Eine **inaktive Kopie** des
   bisherigen `SV_VAR_DIR` anlegen unter
   `/var/lib/svagent/index-20261106-catalog-857e341955282ed7`.
   Darin muss `qdrant/` eine konsistente Kopie des bisherigen `QDRANT_PATH`
   sein. Falls Qdrant bisher außerhalb des Var-Verzeichnisses liegt, diesen
   Bestand ebenfalls im gestoppten Zustand dorthin kopieren. Keine Symlinks
   in diesen öffentlichen Indexpfaden verwenden.
4. **Nicht den frischen Qdrant-Ordner blind über den alten legen.** Eigene
   Dokumente verwenden inzwischen `sv_user_documents` im selben Qdrant-Store.
   Der Offline-Helper überträgt nur die neue öffentliche Collection/Alias
   in die inaktive Kopie und erhält private sowie alte öffentliche Collections:

   ```sh
   /opt/svagent/current/venv/bin/python \
     /opt/svagent/current/app/knowledge/scripts/stage_public_index.py \
     --source /var/lib/svagent/import-20261106/sv-index-857e341955282ed7 \
     --target /var/lib/svagent/index-20261106-catalog-857e341955282ed7
   ```

   Nur auf der entbehrlichen Stagingkopie ausführen. Der Helper lehnt aktive
   Qdrant-Locks, Symlinks, bestehende neue Collection-Namen, falsche Build-IDs
   und inkonsistente Zähler ab. Bei Abbruch Kopie verwerfen und neu anlegen;
   der bisher aktive Bestand wurde dadurch nicht verändert. Mit passendem
   venv und ausreichend Speicher für beide Indexstände ausführen.
5. Eigentümer/Dateirechte der neuen Stagingkopie für den bisherigen
   Dienstbenutzer herstellen. SQLite-Build-ID und `index-state.json` müssen
   beide `857e341955282ed7` enthalten; öffentlicher Alias27698 Punkte,
   davon14979 mit Dense-Vektor. Bestehende private Collection/Aliasse müssen
   weiterhin vorhanden sein. Mit dem neuen Stand Quellen und mindestens
   `search_knowledge` für Kinderimpfangebot + `insurer: svs` prüfen.
   Smoke-Tests dürfen eine eigene temporäre private SQLite verwenden.
   Alle CLI-Prozesse müssen vor dem Dienststart beendet sein (Embedded-Lock).
6. Erst nach bestandenem Stagingtest die drei **öffentlichen** Pfade zusammen
   in der aktiven Dienstkonfiguration umstellen:

   ```dotenv
   SV_VAR_DIR=/var/lib/svagent/index-20261106-catalog-857e341955282ed7
   SV_DB_PATH=/var/lib/svagent/index-20261106-catalog-857e341955282ed7/knowledge.sqlite
   QDRANT_PATH=/var/lib/svagent/index-20261106-catalog-857e341955282ed7/qdrant
   ```

   `SV_PRIVATE_DB` auf dem in Schritt3 festgestellten bisherigen effektiven
   absoluten Pfad halten, auch wenn die Variable zuvor ungesetzt war.
   `SV_DEMO_DB`, Statistikdatenbank, Schlüssel, Quellverzeichnis und
   Embedding-Profil unverändert halten. Die bisherige private DB darf nicht
   auf einen leeren oder veralteten kopierten Default umgeleitet werden; ihr
   Elternverzeichnis später nicht als vermeintlichen alten Index löschen.
7. Nur svagent neu starten; `/health`, öffentliche Suche mit SVS/BVAEB und
   Quellenlesen prüfen. Anschließend tatsächliche Chatantworten separat
   testen: diese sind nicht durch den lokalen Retrieval-Test abgenommen.
   Erst dann als „deployed“ melden und gegebenenfalls die bisherige
   Automatik fortsetzen. Kein zweiter Uvicorn-Worker für Embedded Qdrant.

**Rückweg:** bisherigen Index, öffentliche SQLite/Formularvorlagen, Indexzustand
und Dienst-Environment sichern. Vor dem **ersten** Start mit dem neuen Stand
kann die unbenutzte Stagingkopie verworfen und der bisherige Stand gestartet
werden. Nach dem Start können private Dokument-Vektoren im neuen Store bereits
aktualisiert worden sein: **dann nicht pauschal QDRANT_PATH auf die alte Kopie
zurückstellen.** Stattdessen den Dienst stoppen, im weiterhin aktuellen Store
nur den öffentlichen Alias auf die dort erhaltene alte öffentliche Collection
zurückstellen und ausschließlich die passende alte öffentliche SQLite, forms/
und index-state.json/law-tiers.tsv wiederherstellen. Aktuelle private Collections,
private Aliasse und der explizite private DB-Pfad bleiben erhalten. Danach den
Dienst mit dem konsistenten alten öffentlichen Stand im aktuellen Store starten.
So gehen keine privaten Vektoränderungen seit dem Wechsel verloren.

Fehlgeschlagene Stagingkopien nicht weiterverwenden. Der Helper löscht keine
alten Collections und ändert weder Serverkonfiguration noch Dienst oder Remote.

## Lokal reproduzieren

Die Build-ID berücksichtigt auch Dateigröße und Änderungszeit der Quellen.
Ein anders extrahierter Export kann daher eine andere ID ergeben; bei einem
Neubau stets den gesamten zusammengehörigen Stand übernehmen, keine Dateien
aus verschiedenen Builds mischen.

Mit derselben PR-Codebasis, vollständigem UC1-Bestand und serverseitig/lokal
bereits geschütztem `VOYAGE_API_KEY`, ohne dessen Ausgabe:

```sh
export SV_DATA_DIR=/Pfad/zum/vollstaendigen/UC1-Bestand
export SV_VAR_DIR=/Pfad/zu/einem/frischen/Index
export SV_DB_PATH="$SV_VAR_DIR/knowledge.sqlite"
export QDRANT_PATH="$SV_VAR_DIR/qdrant"
export SV_EMBEDDINGS_CACHE=/Pfad/zum/oeffentlichen/embeddings.sqlite
export VOYAGE_MODEL=voyage-4-large VOYAGE_DIMENSION=1024
sv-knowledge build
sv-knowledge index --dense on
sv-knowledge eval --file knowledge/eval/catalog-v2.yaml --min-pass 1
```

Alle aktivierungsrelevanten Dateien zusammen übernehmen. Eine einzelne
`knowledge.sqlite`, nur ein neuer Katalog im Code oder nur ein Qdrant-Ordner
ist kein vollständiger neuer Indexstand.
