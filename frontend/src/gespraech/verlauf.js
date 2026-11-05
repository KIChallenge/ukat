// Speicher für das Gespräch (localStorage, Schlüssel sv.verlauf.v1). Reine Funktionen bis auf lade/speichere.
// Gespeicherte Daten sind nie vertrauenswürdig (alte Version, von Hand verändert, kaputt): Jede Nachricht und jede
// Karte wird beim Laden geprüft und auf feste Größen begrenzt. Was nicht passt, wird verworfen statt angezeigt.
import { pruefeLesen } from '../api/normalisieren.js'
import { leseSpeicher, schreibeSpeicher } from '../storage.js'

export const VERLAUF_SCHLUESSEL = 'sv.verlauf.v1'
export const MAX_TURNS = 40
const MAX_NACHRICHTEN = 400
const MAX_TEXT = 8000
const ROLLEN = ['user', 'lotse', 'status']

const istObjekt = (w) => w !== null && typeof w === 'object' && !Array.isArray(w)
const istText = (w, max = MAX_TEXT) => typeof w === 'string' && w.length <= max
const textOder = (w, fallback = '', max = MAX_TEXT) => (istText(w, max) ? w : fallback)
const liste = (w, max) => (Array.isArray(w) ? w.slice(0, max) : [])
export const istZeit = (w) => typeof w === 'string' && w.length <= 40 && !Number.isNaN(Date.parse(w))

function bereinigeQuelle(q) {
  if (!istObjekt(q) || !istText(q.id, 80) || !istText(q.titel, 500) || !istText(q.auszug) || !istText(q.zitat, 500)) return null
  const lesen = pruefeLesen(q.lesen)
  return {
    id: q.id,
    titel: q.titel,
    auszug: q.auszug,
    zitat: q.zitat,
    quelleTyp: istText(q.quelleTyp, 40) ? q.quelleTyp : null,
    lesen,
    vollstaendig: lesen === null || q.vollstaendig === true,
    naechsterOffset: Number.isInteger(q.naechsterOffset) ? q.naechsterOffset : null,
  }
}

export function bereinigeAntwortDaten(d) {
  if (!istObjekt(d) || !['belegt', 'nicht_belegt'].includes(d.status) || !istText(d.antwort)) return null
  const erklaerung =
    istObjekt(d.erklaerung) && istText(d.erklaerung.text, 6000)
      ? {
          text: d.erklaerung.text,
          sprache: textOder(d.erklaerung.sprache, 'de', 10),
          leichteSprache: d.erklaerung.leichteSprache === true,
          hinweis: textOder(d.erklaerung.hinweis, '', 600),
        }
      : null
  return {
    status: d.status,
    antwort: d.antwort,
    quellen: liste(d.quellen, 12).map(bereinigeQuelle).filter(Boolean),
    aussagen: liste(d.aussagen, 12)
      .filter((a) => istObjekt(a) && istText(a.text) && istText(a.quellen_id, 80) && istText(a.beleg))
      .map((a) => ({ text: a.text, quellen_id: a.quellen_id, beleg: a.beleg })),
    erklaerung,
    hinweis: textOder(d.hinweis, '', 1500),
    modell: null, // Modellnamen werden nie gespeichert
    modus: null,
    ablauf: [],
    abbruch: null,
    modellAufrufe: null,
  }
}

export function bereinigeBeleg(b) {
  if (!istObjekt(b) || !istText(b.zitat, 500) || !istText(b.text)) return null
  return {
    art: b.art === 'zitat' ? 'zitat' : 'katalog', // 'zitat' = wörtlich aus der Quelle, 'katalog' = Aussage im Leistungskatalog
    titel: textOder(b.titel, '', 500),
    zitat: b.zitat,
    text: b.text,
    stand: istText(b.stand, 40) ? b.stand : null,
    lesen: pruefeLesen(b.lesen),
  }
}

export function bereinigeKarte(k) {
  if (!istObjekt(k)) return null
  if (k.art === 'weg') {
    if (!istText(k.leistungId, 80) || !istText(k.titel, 500)) return null
    return {
      art: 'weg',
      leistungId: k.leistungId,
      titel: k.titel,
      grund: textOder(k.grund, '', 1000),
      angabe: istText(k.angabe, 300) ? k.angabe : null,
      hauptleistung: k.hauptleistung === true,
      belege: liste(k.belege, 4).map(bereinigeBeleg).filter(Boolean),
    }
  }
  if (k.art === 'antwort') {
    const daten = bereinigeAntwortDaten(k.daten)
    return daten ? { art: 'antwort', daten, aufgezeichnet: k.aufgezeichnet === true } : null
  }
  if (k.art === 'grenze') {
    const g = k.grenze
    if (!istObjekt(g) || !istText(g.titel, 300) || !istText(g.text, 1500) || !istText(k.frage, 1000)) return null
    return {
      art: 'grenze',
      frage: k.frage,
      grenze: {
        art: textOder(g.art, 'diagnose', 30),
        titel: g.titel,
        text: g.text,
        verweise: liste(g.verweise, 6).filter((v) => istText(v, 300)),
      },
    }
  }
  if (k.art === 'hinweis' && istText(k.text, 1000)) return { art: 'hinweis', text: k.text }
  return null
}

export function bereinigeNachricht(n) {
  if (!istObjekt(n) || !istText(n.id, 80) || !ROLLEN.includes(n.rolle) || !istZeit(n.zeit)) return null
  const chips = Array.isArray(n.chips)
    ? n.chips
        .slice(0, 6)
        .filter((c) => istObjekt(c) && istText(c.id, 120) && istText(c.label, 200))
        .map((c) => ({ id: c.id, label: c.label, art: textOder(c.art, 'start', 20), frage: istText(c.frage, 40) ? c.frage : null, option: istText(c.option, 40) ? c.option : null }))
    : null
  return {
    id: n.id,
    rolle: n.rolle,
    zeit: n.zeit,
    text: textOder(n.text),
    warum: istText(n.warum, 600) ? n.warum : null,
    karten: liste(n.karten, 6).map(bereinigeKarte).filter(Boolean),
    chips: chips && chips.length > 0 ? chips : null,
    anhang: n.anhang === 'brief' ? 'brief' : null,
    aufgezeichnet: n.aufgezeichnet === true,
  }
}

// Höchstens max Gesprächsrunden (= Nachrichten der Person) behalten, dazu alles danach
export function begrenzeTurns(nachrichten, max = MAX_TURNS) {
  const stellen = nachrichten.reduce((liste, n, i) => (n.rolle === 'user' ? [...liste, i] : liste), [])
  if (stellen.length <= max) return nachrichten
  return nachrichten.slice(stellen[stellen.length - max])
}

export function bereinigeNachrichten(roh) {
  const sauber = liste(roh, MAX_NACHRICHTEN).map(bereinigeNachricht).filter(Boolean)
  // Auswahlknöpfe gelten nur an der letzten Nachricht der Lotsin
  const letzte = sauber.map((n) => n.rolle).lastIndexOf('lotse')
  return begrenzeTurns(sauber.map((n, i) => (i === letzte ? n : { ...n, chips: null })))
}

export function leerVerlauf() {
  return { nachrichten: [], akte: null }
}

export function ladeVerlauf(bereinigeAkte = () => null) {
  const roh = leseSpeicher(VERLAUF_SCHLUESSEL)
  if (!roh) return leerVerlauf()
  try {
    const daten = JSON.parse(roh)
    if (!istObjekt(daten) || daten.v !== 1) return leerVerlauf()
    return { nachrichten: bereinigeNachrichten(daten.nachrichten), akte: bereinigeAkte(daten.akte) }
  } catch {
    return leerVerlauf()
  }
}

export function speichereVerlauf({ nachrichten, akte = null }) {
  schreibeSpeicher(VERLAUF_SCHLUESSEL, JSON.stringify({ v: 1, nachrichten: begrenzeTurns(nachrichten), akte }))
}

export function loescheVerlauf() {
  schreibeSpeicher(VERLAUF_SCHLUESSEL, null)
}

export const formatZeit = (iso) => new Date(iso).toLocaleTimeString('de-AT', { hour: '2-digit', minute: '2-digit' })

// „Heute“ oder das Datum; nur Tageswechsel bekommen einen Trenner
export function tagesBeschriftung(iso, jetzt = new Date()) {
  const tag = new Date(iso)
  const gleich = (a, b) => a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate()
  if (gleich(tag, jetzt)) return 'Heute'
  const gestern = new Date(jetzt)
  gestern.setDate(jetzt.getDate() - 1)
  return gleich(tag, gestern) ? 'Gestern' : tag.toLocaleDateString('de-AT')
}
export const tagesSchluessel = (iso) => {
  const d = new Date(iso)
  return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`
}
