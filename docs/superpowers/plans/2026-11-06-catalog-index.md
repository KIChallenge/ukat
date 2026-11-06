# Quellenbelegter Katalog und Index – Implementation Plan

**Goal:** Fehlende Katalogthemen aus den UC1-Quellen ergänzen und einen vollständigen, außerhalb Git übergebbaren Suchindex bauen.

**Architecture:** Bestehender YAML-Katalog und unveränderte Build-/Index-CLI. Jede neue Aussage bekommt einen auflösbaren Quellenverweis. Ein lokales, versioniertes Artefakt enthält den zusammengehörigen SQLite-/Qdrant-Stand und Formularvorlagen.

**Tech Stack:** Python, YAML, SQLite, embedded Qdrant, Voyage voyage-4-large/1024.

## Grenzen

Nur vorhandene UC1-Quellen; keine erfundenen Ansprüche, Beträge oder Kursorte. Kein Serverzugriff/-Deploy, kein main-Push/-Merge. PR auf KIChallenge/ukat, Claude merged. Quellen, Index, Embeddings und Zugangsdaten bleiben außerhalb Git. Die Vorgaben vom 6. November ersetzen historische private-Repo-/Serverfreigaben.

## Aufgaben

- [x] Befunde und aktuellen Katalog lesen; UC1-Bestand lokal vollständig laden.
- [x] knowledge/catalog/benefits.yaml ergänzen: belegte Inhalte, auflösbare law/source/form-Referenzen, Träger-/Regionsmetadaten, Suchformulierungen und ausdrücklich unbekannte Details.
- [x] knowledge/eval/catalog-v2.yaml als gezielte Fälle für Suche und Leistungsbündel ergänzen; Träger SVS/BVAEB und fehlende Bewegt-im-Park-Orte abdecken. Referenzen mit vollständigem Quellenbestand auflösen.
- [x] Lokal `sv-knowledge build` und `sv-knowledge index --dense on` in frischem SV_VAR_DIR/QDRANT_PATH ausführen, ohne aktive Daten zu überschreiben. Model voyage-4-large,1024, Parser5 nach gesondert freigegebener Nachsatzkorrektur; unveränderte Verträge.
- [x] Retrieval und get_benefit mit echten Daten prüfen; gesamten Testsatz `python -m pytest -q tests knowledge/tests` vor Push ausführen. Indexzustand und SQLite-Build-ID müssen übereinstimmen.
- [x] Zusammengehörige knowledge.sqlite, qdrant/, forms/, index-state.json sowie öffentliche Prüfergebnisse/Manifest in ein lokales Archiv mit SHA256 packen. Keine privaten Datenbanken, Schlüssel oder Sitzungen. knowledge/docs/catalog-index-handoff-20261106.md enthält Dateipfad, Prüfsumme, Code-/Buildstand, sichere Übernahme und Rückweg für Claude.
- [x] PR-Unterlagen auf codex/catalog-index-20261106 vorbereiten und Artefaktübergabe dokumentieren.
- [ ] Git-Abschluss: Feature-Branch pushen, PR auf KIChallenge/ukat öffnen. Nicht selbst mergen oder deployen.

## Gesondert freigegebene Ergänzungen und Abnahme

Markus hat die Parserkorrektur mit Regressionstest sowie die belegten Pflegegeldbeträge2026 ausdrücklich ergänzt. Parser5 behandelt schlussteil als Textblock. Ein Offline-Staging-Helper importiert ausschließlich den öffentlichen Index in eine inaktive Kopie und erhält private/alte Collections.

Lokal abgenommen: Build857e341955282ed7,27698Chunks/14979Dense-Vektoren;18/18Hybrid+18/18Keyword;1023Tests/1Skip;echter vollständiger Index im Offline-Staging mit erhaltenen synthetischen privaten Vektoren/Aliassen/DB. Archiv und alle Manifestdateien nach Entpacken geprüft. Serverseitige Übernahme und Live-Chatprüfung liegen bei Claude.
