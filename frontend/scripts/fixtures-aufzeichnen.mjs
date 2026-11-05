// Zeichnet die öffentlichen Werkzeuge für die Wiedergabe auf: node scripts/fixtures-aufzeichnen.mjs [basisadresse]
// Es werden nur öffentliche Werkzeuge ohne Anmeldung aufgerufen. Es gibt weder Cookies noch Tokens, und es wird keine
// Demo-Sitzung gestartet. Ergebnis: public/fixtures/<id>.jsonl (Zeile 1 Metadaten, danach { t_ms, chunk }).
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { ereignisseAlsFixtureZeilen, frageZuEreignissen } from '../src/stream/transcode.js'

const BASIS = (process.argv[2] ?? 'https://svagent.markusstoeger.com').replace(/\/$/, '')
const ZIEL = join(dirname(fileURLToPath(import.meta.url)), '..', 'public', 'fixtures')
const DATUM = new Date().toISOString().slice(0, 10)
mkdirSync(ZIEL, { recursive: true })

const speichere = (id, zeilen) => {
  writeFileSync(join(ZIEL, `${id}.jsonl`), zeilen.join('\n') + '\n', 'utf8')
  console.log('geschrieben:', id)
}

async function post(pfad, body) {
  const antwort = await fetch(BASIS + pfad, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(70000),
  })
  return { status: antwort.status, text: await antwort.text(), retryAfter: Number(antwort.headers.get('Retry-After')) || 0 }
}

async function werkzeug(id, name, args) {
  const antwort = await post(`/api/v1/tools/${name}`, args)
  if (antwort.status !== 200) throw new Error(`${name} ${JSON.stringify(args)}: HTTP ${antwort.status}`)
  JSON.parse(antwort.text) // muss gültiges JSON sein
  const meta = { quelle: `aufgezeichnet von /api/v1/tools/${name}`, datum: DATUM, typ: 'json', contentType: 'application/json', tool: name, args }
  speichere(id, [JSON.stringify(meta), JSON.stringify({ t_ms: 0, chunk: antwort.text })])
}

const LEISTUNGEN = ['pflegegeld', 'medizinische_rehabilitation', 'medizinische_hauskrankenpflege', 'rezeptgebuehrenbefreiung', 'fahrtkostenzuschuss']

await werkzeug('search_knowledge_alltag', 'search_knowledge', { query: 'Meine Mutter braucht Hilfe im Alltag', limit: 10 })
await werkzeug('search_knowledge_spital', 'search_knowledge', { query: 'Meine Mutter wurde aus dem Spital entlassen', limit: 10 })
for (const id of LEISTUNGEN) await werkzeug(`get_benefit_${id}`, 'get_benefit', { benefit_id: id, view: 'details' })
await werkzeug('get_form_pva_pflegegeld', 'get_form', { form_id: 'pva_pflegegeld' })
await werkzeug('read_source_page_guide_47', 'read_source_page', { source_id: 'oegk_serviceratgeber_2026', page: 47 })

// /frage mit leichte_sprache, dann in die Stromform umgewandelt (Inhalt echt, Ablauf nachgestellt)
let antwort
for (let versuch = 1; versuch <= 4; versuch++) {
  antwort = await post('/api/v1/frage', { frage: 'Was ist Pflegegeld?', leichte_sprache: true })
  if (antwort.status !== 429) break
  const warte = Math.max(antwort.retryAfter, 60) + 5
  console.log(`429 (gemeinsames KI-Budget), warte ${warte} s …`)
  await new Promise((fertig) => setTimeout(fertig, warte * 1000))
}
if (antwort.status !== 200) throw new Error(`/frage: HTTP ${antwort.status}`)
const frage = JSON.parse(antwort.text)
frage.modell = null // keine Modellangabe in Aufzeichnungen
if (!frage.erklaerung) throw new Error('Die Antwort enthält keine Erklärung. Bitte erneut aufzeichnen.')
const meta = { quelle: 'transkodiert aus /frage', datum: DATUM, typ: 'sse', contentType: 'text/event-stream', hinweis: 'Inhalt echt, Zeitablauf nachgestellt' }
speichere('frage_pflegegeld_leicht', ereignisseAlsFixtureZeilen(frageZuEreignissen(frage), meta))

// Fehlerfälle (synthetisch nach dem Schnittstellenvertrag; keine Aufzeichnung eines echten Fehlers)
const syntheticMeta = (hinweis) => ({ quelle: 'synthetisch nach Vertrag, nicht aufgezeichnet', datum: DATUM, typ: 'sse', contentType: 'text/event-stream', hinweis })
const anfang = frageZuEreignissen(frage).slice(0, 4) // Status, Status, Quellen, Status der Erklärung
const teil1 = { event: 'explanation_delta', daten: { text: 'Das Pflegegeld ist eine monat' } }
const teil2 = { event: 'explanation_delta', daten: { text: 'liche Geldleistung, die ' } }
speichere(
  'fehler_error_done_false',
  ereignisseAlsFixtureZeilen(
    [...anfang, teil1, teil2, { event: 'error', daten: { code: 502, message: 'Der KI-Dienst hat eine ungültige Antwort geliefert.' } }, { event: 'done', daten: { ok: false } }],
    syntheticMeta('Fehler nach dem Beginn der Erklärung: error, dann done mit ok=false'),
  ),
)
speichere('fehler_eof_ohne_result', ereignisseAlsFixtureZeilen([...anfang, teil1, teil2], syntheticMeta('Der Strom endet ohne result und ohne done')))
speichere(
  'grenze_ohne_delta',
  ereignisseAlsFixtureZeilen(
    [
      { event: 'status', daten: { phase: 'suche', text: 'Ich suche passende Originalquellen.' } },
      { event: 'status', daten: { phase: 'belege', text: 'Ich prüfe die Zitate.' } },
      {
        event: 'result',
        daten: {
          status: 'nicht_belegt',
          antwort: 'Das weiß ich nicht. In den vorliegenden Unterlagen habe ich dazu keine belegte Stelle gefunden.',
          quellen: [],
          aussagen: [],
          modell: null,
          hinweis: 'Diese Frage betrifft die medizinische Grenze. SV-Lotse gibt keine Diagnose und keinen Therapierat.',
          erklaerung: null,
        },
      },
      { event: 'done', daten: { ok: true } },
    ],
    syntheticMeta('Medizinische Grenze: result ohne explanation_delta'),
  ),
)
console.log('fertig')
