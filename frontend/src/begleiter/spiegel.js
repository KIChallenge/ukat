// Begleiter-Modus: Spiegel der Seite (Gastgeber-Seite).
// rrweb baut die sichtbare Seite als Bauplan (DOM) nach und meldet jede Änderung. Es wird KEIN Bildschirmfoto
// gemacht (getDisplayMedia geht auf iPhones nicht). rrweb wird erst beim Start geladen (import()), damit die
// normale Seite klein bleibt.
//
// Datenschutz: Aufgezeichnet wird nur, solange eine Person zuschaut, und nur im Arbeitsspeicher. Es gibt weder
// Speicherung noch Protokoll. Eingaben in Feldern werden verdeckt (maskAllInputs). Alles, was zu dieser
// Funktion selbst gehört (Klasse „rr-block“), wird nicht übertragen.

export const SPIEGEL_AUSNAHME_KLASSE = 'rr-block'

const SAMMEL_MS = 120 // Änderungen werden gesammelt und alle 120 ms gebündelt gesendet

/**
 * @param senden  Funktion, die einen Body ({type:"ereignisse", e:[…]}) an die mitschauende Person schickt
 * @returns Promise<{ stopp() }>
 */
export async function starteSpiegel({ senden }) {
  const { record } = await import('rrweb')
  let puffer = []
  let aktiv = true

  function leeren() {
    if (!aktiv || puffer.length === 0) return
    const paket = puffer
    puffer = []
    senden({ type: 'ereignisse', e: paket })
  }

  const stoppAufnahme = record({
    emit(ereignis) {
      puffer.push(ereignis)
    },
    maskAllInputs: true,
    blockClass: SPIEGEL_AUSNAHME_KLASSE,
    recordCanvas: false,
    collectFonts: false,
    inlineStylesheet: true,
    // Mausbewegung und Klicks werden nicht gespiegelt: Gezeigt wird nur mit dem roten Punkt.
    sampling: { mousemove: false, mouseInteraction: false, scroll: 100, input: 'last' },
  })

  const takt = setInterval(leeren, SAMMEL_MS)

  return {
    stopp() {
      if (!aktiv) return
      aktiv = false
      clearInterval(takt)
      puffer = []
      if (typeof stoppAufnahme === 'function') stoppAufnahme()
    },
  }
}
