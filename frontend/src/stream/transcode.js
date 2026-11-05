// Wandelt eine fertige /frage-Antwort (JSON) in die Ereignisse des Stroms um. Der INHALT ist echt, der ZEITABLAUF ist
// nachgestellt. Deshalb heißen solche Fixtures „transkodiert aus /frage“ und nie „aufgezeichneter Strom“.
// Reine Funktionen, auch für das Aufzeichnungsskript in Node nutzbar.
const DELTA_ZEICHEN = 24

export function frageZuEreignissen(antwort) {
  const ereignisse = [
    { event: 'status', daten: { phase: 'suche', text: 'Ich suche passende Originalquellen.' } },
    { event: 'status', daten: { phase: 'belege', text: 'Ich prüfe die Zitate.' } },
    {
      event: 'sources',
      daten: { antwort: antwort.antwort ?? '', quellen: antwort.quellen ?? [], aussagen: antwort.aussagen ?? [] },
    },
  ]
  const erklaerung = antwort.erklaerung
  if (erklaerung && typeof erklaerung.text === 'string' && erklaerung.text !== '') {
    ereignisse.push({
      event: 'status',
      daten: {
        phase: 'erklaerung',
        text: 'KI-Erklärung – bitte mit den Originalquellen vergleichen.',
        hinweis: erklaerung.hinweis ?? '',
      },
    })
    // In Stücken ausgeben, an Zeichengrenzen (nicht mitten in einem Codepoint)
    const zeichen = Array.from(erklaerung.text)
    for (let i = 0; i < zeichen.length; i += DELTA_ZEICHEN) {
      ereignisse.push({ event: 'explanation_delta', daten: { text: zeichen.slice(i, i + DELTA_ZEICHEN).join('') } })
    }
  }
  ereignisse.push({ event: 'result', daten: antwort })
  ereignisse.push({ event: 'done', daten: { ok: true } })
  return ereignisse
}

export const ereignisAlsText = (ereignis) => `event: ${ereignis.event}\ndata: ${JSON.stringify(ereignis.daten)}\n\n`

// Als Fixture-Zeilen: erste Zeile Metadaten, dann je Ereignis { t_ms, chunk }. Abstand nachgestellt.
export function ereignisseAlsFixtureZeilen(ereignisse, meta, { abstandMs = 80, deltaMs = 45 } = {}) {
  const zeilen = [JSON.stringify(meta)]
  let t = 0
  for (const ereignis of ereignisse) {
    zeilen.push(JSON.stringify({ t_ms: t, chunk: ereignisAlsText(ereignis) }))
    t += ereignis.event === 'explanation_delta' ? deltaMs : abstandMs
  }
  return zeilen
}
