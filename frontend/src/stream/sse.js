// Inkrementeller Parser für Server-Sent Events (Text-Ereignisstrom). Reine Funktionen ohne React und ohne Netzwerk:
// Live-Antworten und die Wiedergabe von Aufzeichnungen laufen durch genau diesen einen Parser.
//
// Wichtig laut Vertrag: Ein Netzwerkpaket ist nicht ein Ereignis. Pakete können an beliebigen Byte-Grenzen enden, auch
// mitten in einem UTF-8-Zeichen oder zwischen \r und \n. Deshalb: Bytes inkrementell dekodieren, Text puffern und nur
// vollständige Ereignisse (Leerzeile) herausgeben.

export class SseUnvollstaendig extends Error {
  constructor() {
    super('Der Ereignisstrom endete mitten in einem Ereignis.')
    this.name = 'SseUnvollstaendig'
  }
}

export class SseParser {
  constructor() {
    this.puffer = ''
    this.ereignis = ''
    this.daten = []
    this.hatInhalt = false
  }

  // Fügt dekodierten Text hinzu und gibt die dadurch vollständig gewordenen Ereignisse zurück: [{ event, daten }]
  einspeisen(text) {
    this.puffer += text
    const fertig = []
    let start = 0
    for (;;) {
      const zeilenende = /\r\n|\n|\r/g
      zeilenende.lastIndex = start
      const treffer = zeilenende.exec(this.puffer)
      if (!treffer) break
      // Ein \r ganz am Ende kann zu einem \r\n gehören, dessen \n noch nicht angekommen ist: warten
      if (treffer[0] === '\r' && treffer.index + 1 === this.puffer.length) break
      const zeile = this.puffer.slice(start, treffer.index)
      start = treffer.index + treffer[0].length
      const ereignis = this.zeile(zeile)
      if (ereignis) fertig.push(ereignis)
    }
    this.puffer = this.puffer.slice(start)
    return fertig
  }

  zeile(zeile) {
    if (zeile === '') {
      // Leerzeile beendet ein Ereignis; ohne Inhalt ist es nur ein Trenner
      if (!this.hatInhalt) return null
      const ereignis = { event: this.ereignis || 'message', daten: this.daten.join('\n') }
      this.ereignis = ''
      this.daten = []
      this.hatInhalt = false
      return ereignis
    }
    if (zeile.startsWith(':')) return null // Kommentar (Keep-alive)
    const trenner = zeile.indexOf(':')
    const feld = trenner < 0 ? zeile : zeile.slice(0, trenner)
    let wert = trenner < 0 ? '' : zeile.slice(trenner + 1)
    if (wert.startsWith(' ')) wert = wert.slice(1)
    if (feld === 'event') {
      this.ereignis = wert
      this.hatInhalt = true
    } else if (feld === 'data') {
      this.daten.push(wert)
      this.hatInhalt = true
    } // id und retry brauchen wir nicht
    return null
  }

  // Ende des Datenstroms: Ein angefangenes Ereignis oder ein Rest im Puffer heißt „unterbrochen“.
  ende() {
    return { unvollstaendig: this.puffer !== '' || this.hatInhalt }
  }
}

// Liest einen ReadableStream (Response.body) und gibt Ereignis für Ereignis heraus.
// Wirft SseUnvollstaendig, wenn der Strom mitten im Ereignis endet. Abbruch über signal beendet still mit AbortError.
export async function* leseSse(body, signal) {
  const leser = body.getReader()
  const dekoder = new TextDecoder('utf-8')
  const parser = new SseParser()
  const abbrechen = () => leser.cancel().catch(() => {})
  signal?.addEventListener('abort', abbrechen, { once: true })
  try {
    for (;;) {
      const { done, value } = await leser.read()
      if (done) break
      for (const ereignis of parser.einspeisen(dekoder.decode(value, { stream: true }))) yield ereignis
    }
    for (const ereignis of parser.einspeisen(dekoder.decode())) yield ereignis
    if (parser.ende().unvollstaendig) throw new SseUnvollstaendig()
  } finally {
    signal?.removeEventListener('abort', abbrechen)
    leser.releaseLock?.()
  }
}
