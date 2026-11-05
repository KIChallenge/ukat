// Liest einen Server-Sent-Events-Strom aus fetch() (response.body). EventSource geht hier nicht, weil der Stream per
// POST mit CSRF-Kopfzeile startet. Netzwerk-Häppchen sind NICHT gleich Ereignisse: UTF-8 wird fortlaufend dekodiert
// und erst an einer Leerzeile („\n\n“) ein Ereignis abgeschlossen. Ein unvollständiger Rest am Ende wird verworfen.
// Liefert { event, data } mit bereits geparstem JSON in data.
export async function* leseEreignisse(body) {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let puffer = ''
  let fertig = false
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) {
        fertig = true
        break
      }
      // \r\n und einzelnes \r zu \n; ein \r ganz am Ende wartet auf das nächste Häppchen (könnte \r\n sein)
      puffer = (puffer + decoder.decode(value, { stream: true })).replace(/\r\n|\r(?!$)/g, '\n')
      let grenze
      while ((grenze = puffer.indexOf('\n\n')) !== -1) {
        const ereignis = parseBlock(puffer.slice(0, grenze))
        puffer = puffer.slice(grenze + 2)
        if (ereignis) yield ereignis
      }
    }
  } finally {
    // Bricht der Aufrufer vorzeitig ab (break, Fehler), den Strom sauber schließen
    if (!fertig) reader.cancel().catch(() => {})
  }
}

export function parseBlock(block) {
  let event = 'message'
  const daten = []
  for (const zeile of block.split('\n')) {
    if (zeile === '' || zeile.startsWith(':')) continue
    const trenner = zeile.indexOf(':')
    const feld = trenner === -1 ? zeile : zeile.slice(0, trenner)
    let wert = trenner === -1 ? '' : zeile.slice(trenner + 1)
    if (wert.startsWith(' ')) wert = wert.slice(1)
    if (feld === 'event') event = wert
    else if (feld === 'data') daten.push(wert)
  }
  if (daten.length === 0) return null
  try {
    return { event, data: JSON.parse(daten.join('\n')) }
  } catch {
    const fehler = new Error('Ungültiges Ereignis im Antwortstrom.')
    fehler.code = 'unterbrochen'
    throw fehler
  }
}
