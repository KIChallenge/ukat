# SV-Lotse — ehrlicher KI-Lotse durch die österreichische Sozialversicherung

Von der Lebenslage („Meine Mutter braucht Hilfe im Alltag“) zur passenden Leistung, Stelle, zum Formular und
Dokument — mit **wörtlich geprüften Zitaten** aus offiziellen Quellen, einem ehrlichen **„Das weiß ich nicht“** und
einer festen **medizinischen Grenze** (keine Diagnosen, keine medizinische Beratung).

![Kurzer Rundgang](docs/images/tour.gif)

**Hackathon-Projekt** der KI Challenge 2026 der österreichischen Sozialversicherung (Wien, 5.–6. November 2026),
Use Case 1 „Versicherten-Chatbot“, Team aus drei Studierenden. Prototyp mit ausschließlich synthetischen Daten,
kein offizielles Angebot der Sozialversicherung.

## Was der Prototyp kann

- Belegte Antworten: Jede Aussage hat ein Zitat, das technisch im Quelltext gefunden werden muss; sonst „Das weiß ich nicht“ mit nächstem Schritt.
- Medizinische Grenze: Werte, Risiken, Dosen, Selbstdiagnose → feste Antwort und Verweis; Notfälle zuerst.
- Für Menschen über 50: große Schrift, Leichte Sprache, mehrere Sprachen, eine Frage nach der anderen mit Antwortknöpfen.
- Gedächtnis unter Kontrolle der Person: sichtbare Einträge, Kreuz je Eintrag, keine Kennungen oder Krankheiten.
- Formular im Chat: Werte nur aus eigenen Angaben, PDF-Entwurf „vor Verwendung prüfen“, keine Einreichung.
- Begleiter-Modus: QR-Code, eine Helferin schaut am eigenen Handy zu (nur lesen, Ende-zu-Ende verschlüsselt) und zeigt mit einem roten Laserpunkt.

## Schnellstart (Windows)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-lokal.ps1
```

Beim ersten Start `.env` bearbeiten (Modell-Endpunkt und Schlüssel, siehe `.env.example`) und erneut starten.
Die Adresse `https://<WLAN-IP>:5173` und ein QR-Code fürs Handy werden angezeigt. Ohne Internet und ohne Modell:
`?praesentation=1` → Kontomenü → „Demo-Modus (aufgezeichnet)“.

Details, Architektur, Konfiguration, Tests und Grenzen: [README.md](README.md) (Englisch).

## Team

Samuel Konrad (Wissensbasis, Chat-Oberfläche, Gedächtnis), Markus Stoeger (Backend, Betrieb),
Yehor Vorobiov (Frontend-Grundlage, Begleiter-Modus).
