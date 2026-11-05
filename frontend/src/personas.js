// (Stand: feste Beispielperson ohne Anmeldung)
// Beispielperson des Prototyps. Alles frei erfunden, keine echten Daten, keine Sozialversicherungsnummern.
// Es gibt keine Anmeldung (laut Schnittstellenvertrag kein Login) und keine Personenauswahl: Die Heldin ist Lena Berger.
// Die ID bleibt 'lena', damit bereits gemerkte Einträge in „Mein Fall“ (sv.fall.v2.lena) erhalten bleiben.
export const LENA = {
  id: 'lena',
  name: 'Lena Berger',
  situation: 'Ihre Mutter Anna wurde gerade aus dem Spital entlassen und braucht jetzt Unterstützung.',
  begruessung: 'Guten Tag, Frau Berger! Hier finden Sie Unterlagen rund um Pflege und Unterstützung.',
  beispiele: ['Pflegegeld', 'Pflege', 'Heilbehelf'],
  // Beispielfragen. Mit schritt = Skriptschritt (Aufzeichnung wählbar); ohne schritt läuft die Frage live.
  fragen: [
    { text: 'Was ist Pflegegeld?', schritt: 'frage-pflegegeld' },
    { text: 'Wie beantrage ich eine Kur oder Rehabilitation?' },
    { text: 'Was ist Rehabilitationsgeld?' },
  ],
  schritte: ['Zuständige Stelle für den Antrag klären', 'Notwendige Unterlagen zusammenstellen', 'Beratungstermin vereinbaren'],
}
