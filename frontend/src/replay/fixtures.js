// Aufzeichnungen abspielen. Format: public/fixtures/<id>.jsonl
//   Zeile 1: Metadaten { quelle, datum, ... }
//   weitere Zeilen: { t_ms, chunk }  (t_ms = Zeit seit Beginn, chunk = Text eines Pakets)
// Die Wiedergabe packt die Pakete in eine echte Response mit ReadableStream. So laufen Live-Antworten und
// Aufzeichnungen durch DENSELBEN Parser. Reine Funktionen ohne React; nur ladeFixture benutzt fetch.
const ID_MUSTER = /^[a-z0-9_]+$/

export function parseFixture(text) {
  const zeilen = text.split(/\r?\n/).filter((zeile) => zeile.trim() !== '')
  if (zeilen.length === 0) throw new Error('Leere Aufzeichnung')
  const meta = JSON.parse(zeilen[0])
  const chunks = zeilen.slice(1).map((zeile) => {
    const eintrag = JSON.parse(zeile)
    if (typeof eintrag.t_ms !== 'number' || typeof eintrag.chunk !== 'string') throw new Error('Ungültige Zeile in der Aufzeichnung')
    return eintrag
  })
  return { meta, chunks }
}

const warteMs = (ms, signal) =>
  new Promise((fertig) => {
    if (ms <= 0) return fertig()
    const timer = setTimeout(fertig, ms)
    signal?.addEventListener('abort', () => (clearTimeout(timer), fertig()), { once: true })
  })

// Lange Pausen der Aufzeichnung werden bei der Wiedergabe auf maxLueckeMs gekürzt.
export function alsResponse(fixture, { maxLueckeMs = 1500, signal } = {}) {
  const kodierer = new TextEncoder()
  const chunks = fixture.chunks
  let naechster = 0
  let letzteZeit = 0
  let beendet = false
  const strom = new ReadableStream({
    async pull(controller) {
      if (beendet) return
      if (naechster >= chunks.length) return controller.close()
      const eintrag = chunks[naechster++]
      await warteMs(Math.min(Math.max(eintrag.t_ms - letzteZeit, 0), maxLueckeMs), signal)
      letzteZeit = eintrag.t_ms
      if (beendet || signal?.aborted) return controller.close()
      controller.enqueue(kodierer.encode(eintrag.chunk))
    },
    cancel() {
      beendet = true
    },
  })
  return new Response(strom, {
    status: fixture.meta.status ?? 200,
    headers: { 'Content-Type': fixture.meta.contentType ?? 'application/json' },
  })
}

// Die Kennung kommt aus unserer festen Tabelle (replay/lotse.js), nie aus Nutzereingaben. Trotzdem prüfen.
export async function ladeFixture(id, { basis = '/fixtures/', fetchFn = fetch } = {}) {
  if (!ID_MUSTER.test(id)) throw new Error('Ungültige Kennung einer Aufzeichnung')
  const antwort = await fetchFn(`${basis}${id}.jsonl`)
  if (!antwort.ok) throw new Error(`Aufzeichnung ${id} nicht gefunden`)
  return parseFixture(await antwort.text())
}
