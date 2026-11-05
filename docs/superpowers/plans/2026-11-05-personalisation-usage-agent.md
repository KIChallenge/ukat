# Freigegebener Backend-Ausbau: Sprache, Messung, Agent

Markus hat Sprache/leichte Sprache und technische Tokenmessung freigegeben,
anschließend einen auf zwei Stunden begrenzten Agenten-Prototyp mit höchstens
sechs öffentlichen Werkzeugaufrufen. Zusätzlich bestätigt: KI-Erklärung als
gekennzeichnete Paraphrase neben unveränderten Originalzitaten. Yehors
Frontend-Adapter ist eine Abhängigkeit der gemeinsamen öffentlichen Freigabe;
die Backend-Vorschau darf währenddessen weiterentwickelt werden.

## Entscheidungen und Grenzen

- Die bisherige Antwort mit geprüften Originalzitaten bleibt der Standard.
  Optional `sprache` (kurzer Sprachcode, Standard `de`) und
  `leichte_sprache` (strikter Boolean, Standard false). Bei Personalisierung
  zusätzlich `erklaerung` mit Text, Sprache und sichtbarem KI-Hinweis. Die
  Erklärung ist keine technisch bewiesene Paraphrase und ersetzt keine Quelle.
- Tokenmessung liest ausschließlich Azure-`usage`: Modellaufrufe, gemessene
  Aufrufe, Prompt-/Completion-/Gesamttokens und Cache-Tokens. Fehlende oder
  ungültige Werte bleiben unbekannt. Keine erfundenen Preise/Kosten.
  Auch verworfene bezahlte Modellantworten werden technisch gezählt.
- Eine separate SQLite-Tabelle speichert nur Zeit, Modell, Zähler und Status;
  niemals Fragen, Argumente, Formularwerte, Quelleninhalte oder Konten.
- Agent: Azure wählt aus den neun öffentlichen Vertragswerkzeugen; keine
  privaten Werkzeuge. Höchstens sechs Aufrufe insgesamt und vier Planungsrunden.
  Alle Argumente/Ergebnisse laufen durch denselben Vertrags-Dispatcher.
  Werkzeugausgaben sind Daten, keine Anweisungen. Kein freier Netzwerkzugriff.
- Endausgabe wird aus den tatsächlich erhaltenen Belegen aufgebaut und nutzt
  die bestehende Zitatprüfung. Keine rohen Werkzeug-JSONs in der Antwort.
  `ablauf` enthält nur Werkzeugname, technischen Status und Trefferzahl.
  Modell- und Zeitbudget bleiben begrenzt, der feste Ablauf bleibt Rückfall.
- Keine Diagnosen, Therapie-/Dosis-/Medikamentenempfehlungen. Nur synthetische
  oder freigegebene anonymisierte Challenge-Situationen. Kein neues Kontosystem.

## Schritte

1. Tokenmessung mit Negativtests (unvollständige Usage, API-Fehler, keine
   Belege, kein personenbezogener Loginhalt) ergänzen.
2. Sprachoptionen und getrennte Erklärung mit Schema-/Zitat-Negativtests.
3. Öffentlichen Tool-Loop hinter serverseitigem Schalter ergänzen; Aufruflimit,
   Privat-/unbekannte Tools, Argumentfehler, Tool-Injection und Quellenprüfung testen.
4. Echten Lauf in der internen Servervorschau ausführen; JSON-Beleg außerhalb
   von Git speichern, nur synthetische Daten. Testergebnis ehrlich berichten.
5. Verträge/OpenAPI/Aufgaben pflegen, Python3.12/3.14 prüfen und unabhängig
   reviewen. Veröffentlichung ausschließlich privat, vor jedem Push Volltests.
