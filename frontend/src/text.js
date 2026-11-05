// Kleine Textfunktionen ohne React, damit man sie einzeln testen kann.

// PDF-Auszüge haben harte Zeilenumbrüche und Trennstriche am Zeilenende („Rehabilitations-\ngeld“).
// Nur für die Anzeige: Trennung am Zeilenende zusammenziehen, übrige Umbrüche zu Leerzeichen.
// Der Originaltext bleibt im Backend unverändert.
export function lesbar(text) {
  return text
    // Formulare enthalten Ankreuzfelder als Symbolschrift-Zeichen (Private Use Area, z. B. U+F0A3);
    // ohne die Schrift zeigt der Browser dafür ein Kästchen mit Fragezeichen. Wir zeigen ein neutrales Kästchen.
    .replace(/[-]/g, '☐')
    .replace(/([a-zäöüß])-\s*\n\s*([a-zäöüß])/g, '$1$2')
    .replace(/\s*\n\s*/g, ' ')
    .replace(/ {2,}/g, ' ')
    .trim()
}

function escapeRegex(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

// Zerlegt den Text in Teile und markiert, welche zu den Suchwörtern passen.
// Rückgabe: [{ text: 'vor ', treffer: false }, { text: 'Rehabilitation', treffer: true }, ...]
// Wichtig: Wir bauen React-Elemente daraus, kein HTML-String, damit nichts als Code ausgeführt werden kann.
export function teileNachTreffern(text, query) {
  const woerter = query
    .split(/\s+/)
    .filter((wort) => wort.length >= 2)
    .map(escapeRegex)
  if (woerter.length === 0) return [{ text, treffer: false }]

  // split() mit Klammer-Gruppe liefert abwechselnd: Nicht-Treffer, Treffer, Nicht-Treffer, ...
  const regex = new RegExp(`(${woerter.join('|')})`, 'gi')
  return text
    .split(regex)
    .map((teil, index) => ({ text: teil, treffer: index % 2 === 1 }))
    .filter((teil) => teil.text !== '')
}
