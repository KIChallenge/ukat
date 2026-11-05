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
    .replace(/\.{5,}/g, ' … ') // Punktlinien aus Inhaltsverzeichnissen
    .replace(/\s*\n\s*/g, ' ')
    .replace(/ {2,}/g, ' ')
    .trim()
}

// Erster Satz einer Beschreibung (wörtlich aus der Quelle, nur gekürzt, falls er sehr lang ist)
export function ersterSatz(text, max = 280) {
  const klar = lesbar(text ?? '')
  const satz = klar.split(/(?<=[.!?])\s/)[0] ?? ''
  return satz.length <= max ? satz : `${satz.slice(0, max).replace(/\s\S*$/, '')} …`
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

// Markiert in einem Quellenauszug die vom Backend geprüften Belegstellen (wörtliche Zitate).
// Beide Texte werden vorher gleich „lesbar“ gemacht, damit Zeilenumbrüche den Vergleich nicht stören.
// Findet sich ein Beleg nicht, wird er einfach nicht markiert (nie etwas erfinden).
export function markiereBelege(auszug, belege) {
  const text = lesbar(auszug)
  const bereiche = []
  for (const beleg of belege) {
    const gesucht = lesbar(beleg)
    if (!gesucht) continue
    const start = text.indexOf(gesucht)
    if (start !== -1) bereiche.push([start, start + gesucht.length])
  }
  bereiche.sort((a, b) => a[0] - b[0])

  // überlappende Bereiche zusammenfassen
  const zusammen = []
  for (const [start, ende] of bereiche) {
    const letzter = zusammen[zusammen.length - 1]
    if (letzter && start <= letzter[1]) letzter[1] = Math.max(letzter[1], ende)
    else zusammen.push([start, ende])
  }

  const teile = []
  let position = 0
  for (const [start, ende] of zusammen) {
    if (start > position) teile.push({ text: text.slice(position, start), treffer: false })
    teile.push({ text: text.slice(start, ende), treffer: true })
    position = ende
  }
  if (position < text.length) teile.push({ text: text.slice(position), treffer: false })
  return teile.length ? teile : [{ text, treffer: false }]
}
