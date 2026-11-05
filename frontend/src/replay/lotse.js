import { verarbeiteChat } from '../stream/chat.js'
import { alsResponse, ladeFixture } from './fixtures.js'

// Wiedergabe-Schicht: Aufzeichnung ist Standard, Live nur auf Abruf (Taste L im Präsentationsmodus).
// Ausgewählt wird nach SKRIPTSCHRITT, nie nach dem Text der Eingabe. Ohne Skriptschritt läuft alles live wie bisher.
// Fällt Live aus (Zeitlimit 8 s, Netzwerk, Serverfehler), springt die Anzeige sichtbar auf „Aufgezeichnet“ zurück.
const BASIS = `${import.meta.env?.BASE_URL ?? '/'}fixtures/`
export const LIVE_ZEITLIMIT_MS = 8000

const LEISTUNGEN = ['pflegegeld', 'medizinische_rehabilitation', 'medizinische_hauskrankenpflege', 'rezeptgebuehrenbefreiung', 'fahrtkostenzuschuss']
const leistungsFixtures = Object.fromEntries(LEISTUNGEN.map((id) => [`leistung:${id}`, `get_benefit_${id}`]))
const antrag = { 'formular:pva_pflegegeld': 'get_form_pva_pflegegeld' }

// Tabelle: Skriptschritt -> Schlüssel -> Kennung der Aufzeichnung
export const SCHRITTE = {
  'satz-alltag': { suche: 'search_knowledge_alltag', ...leistungsFixtures, ...antrag },
  'satz-spital': { suche: 'search_knowledge_spital', ...leistungsFixtures, ...antrag },
  'frage-pflegegeld': { strom: 'frage_pflegegeld_leicht' },
  'einrichtung-seite-47': { seite: 'read_source_page_guide_47' },
  // Fehlerfälle zum Üben (synthetisch, nach dem Vertrag nachgestellt)
  'test-fehler': { strom: 'fehler_error_done_false' },
  'test-abbruch': { strom: 'fehler_eof_ohne_result' },
  'test-grenze': { strom: 'grenze_ohne_delta' },
}

// ---- Betriebsart (nur im Speicher; nach dem Neuladen immer wieder „Aufgezeichnet“) ----
let modus = 'replay'
let grund = null
const hoerer = new Set()
const melde = () => hoerer.forEach((fn) => fn())

export const holeModus = () => modus
export const holeGrund = () => grund
export function abonniere(fn) {
  hoerer.add(fn)
  return () => hoerer.delete(fn)
}
export function setzeModus(neu, warum = null) {
  if (neu === modus && warum === grund) return
  modus = neu
  grund = warum
  melde()
}
export const schalteUm = () => setzeModus(modus === 'replay' ? 'live' : 'replay')

// ---- Hilfen ----
export class NichtAufgezeichnet extends Error {
  constructor() {
    super('Diese Anfrage ist nicht aufgezeichnet.')
    this.name = 'NichtAufgezeichnet'
    this.code = 'nicht_aufgezeichnet'
  }
}

const kennung = (schritt, schluessel) => SCHRITTE[schritt]?.[schluessel] ?? null

// Gibt es für diesen Skriptschritt eine Aufzeichnung? (reine Tabellenabfrage, kein Text)
export const istAufgezeichnet = (schritt, schluessel) => kennung(schritt, schluessel) !== null

const mitZeitlimit = (versprechen, ms) =>
  new Promise((erfuellt, abgelehnt) => {
    const timer = setTimeout(() => abgelehnt(new DOMException('Zeitlimit', 'TimeoutError')), ms)
    versprechen.then(
      (wert) => (clearTimeout(timer), erfuellt(wert)),
      (fehler) => (clearTimeout(timer), abgelehnt(fehler)),
    )
  })

// Ausfall heißt: Zeitlimit, kein Netz, Serverfehler. Eine echte Antwort wie 404 oder 422 bleibt eine Antwort.
const istAusfall = (fehler) => fehler?.name === 'TimeoutError' || fehler instanceof TypeError || fehler?.status >= 500

async function fixtureResponse(id, optionen) {
  return alsResponse(await ladeFixture(id, { basis: BASIS }), optionen)
}

// JSON-Werkzeuge. live = Funktion, die die echte Anfrage macht. Ergebnis: { daten, aufgezeichnet }
export async function holeJson({ schritt, schluessel, live }) {
  const id = schritt ? kennung(schritt, schluessel) : null
  if (!schritt) return { daten: await live(), aufgezeichnet: false }
  if (modus === 'replay') {
    if (!id) throw new NichtAufgezeichnet()
    return { daten: await (await fixtureResponse(id)).json(), aufgezeichnet: true }
  }
  try {
    return { daten: await mitZeitlimit(live(), LIVE_ZEITLIMIT_MS), aufgezeichnet: false }
  } catch (fehler) {
    if (!id || !istAusfall(fehler)) throw fehler
    setzeModus('replay', 'Live war nicht erreichbar. Es läuft die Aufzeichnung.')
    return { daten: await (await fixtureResponse(id)).json(), aufgezeichnet: true }
  }
}

// Gestreamte Antwort (SSE). live = Funktion, die eine Response mit Strom liefert. Ergebnis: { zustand, aufgezeichnet }
export async function holeChat({ schritt, live, onZustand, signal }) {
  const id = kennung(schritt, 'strom')
  const spieleAuf = async () => ({
    zustand: await verarbeiteChat(await fixtureResponse(id, { signal }), { onZustand, signal }),
    aufgezeichnet: true,
  })
  if (modus === 'replay') {
    if (!id) throw new NichtAufgezeichnet()
    return spieleAuf()
  }
  let antwort
  try {
    antwort = await mitZeitlimit(live(), LIVE_ZEITLIMIT_MS) // Zeitlimit gilt für den Beginn der Antwort
  } catch (fehler) {
    if (!istAusfall(fehler)) throw fehler
    // Die Anzeige springt sichtbar zurück auf „Aufgezeichnet“. Ohne Aufzeichnung (freie Frage) bleibt der Fehler und die Eingabe.
    setzeModus('replay', 'Live war nicht erreichbar. Es läuft die Aufzeichnung.')
    if (!id) throw fehler
    return spieleAuf()
  }
  return { zustand: await verarbeiteChat(antwort, { onZustand, signal }), aufgezeichnet: false }
}
