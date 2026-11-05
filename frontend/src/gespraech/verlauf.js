// Speicher für das Gespräch (localStorage, Schlüssel sv.verlauf.v1). Reine Funktionen bis auf lade/speichere.
// Gespeicherte Daten sind nie vertrauenswürdig (alte Version, von Hand verändert, kaputt): Jede Nachricht und jede
// Karte wird beim Laden geprüft und auf feste Größen begrenzt. Was nicht passt, wird verworfen statt angezeigt.
import { pruefeLesen } from '../api/normalisieren.js'
import { leseSpeicher, schreibeSpeicher } from '../storage.js'
import { bereinigeBrief } from '../brief/antrag.js'
import { RUECKFRAGEN, SATZ_SKRIPTE } from './skript.js'

export const VERLAUF_SCHLUESSEL = 'sv.verlauf.v1'
export const MAX_TURNS = 40
const MAX_NACHRICHTEN = 400
const MAX_TEXT = 8000
const ROLLEN = ['user', 'lotse', 'status']

const textListe = (w, max = 20, laenge = 1500) => (Array.isArray(w) ? w.slice(0, max) : []).filter((t) => typeof t === 'string' && t.length <= laenge)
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
      entscheidet: textListe(k.entscheidet, 6, 60),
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
  // Karten zum Brief tragen keine Daten: Sie werden beim Anzeigen aus dem gespeicherten Stand des Briefes gebaut
  if (k.art === 'brief' || k.art === 'antrag' || k.art === 'erinnerung') return { art: k.art }
  if (k.art === 'hinweis' && istText(k.text, 1000)) return { art: 'hinweis', text: k.text }
  return null
}

export function bereinigeLeistung(l) {
  if (!istObjekt(l) || !istText(l.id, 80) || !istText(l.name, 300)) return null
  return {
    id: l.id,
    name: l.name,
    zusammenfassung: textOder(l.zusammenfassung, '', 2000),
    bedingungen: liste(l.bedingungen, 8)
      .filter((b) => istObjekt(b) && istText(b.text, 1500))
      .map((b) => ({ text: b.text, zitat: istText(b.zitat, 300) ? b.zitat : null, lesen: pruefeLesen(b.lesen) })),
    zustaendig: liste(l.zustaendig, 8)
      .filter((z) => istObjekt(z) && istText(z.stelle, 300))
      .map((z) => ({ code: textOder(z.code, '', 40), stelle: z.stelle, wann: textOder(z.wann, '', 1500) })),
    schritte: textListe(l.schritte),
    unterlagen: textListe(l.unterlagen),
    formulare: textListe(l.formulare, 5, 80),
    rechtsgrundlage: liste(l.rechtsgrundlage, 8)
      .filter((r) => istObjekt(r) && istText(r.zitat, 300))
      .map((r) => ({ zitat: r.zitat, lesen: pruefeLesen(r.lesen) })),
    unbekannt: textListe(l.unbekannt),
    verwandt: textListe(l.verwandt, 10, 80),
    stand: istText(l.stand, 40) ? l.stand : null,
    aufgezeichnet: l.aufgezeichnet === true,
  }
}

function bereinigeFormular(f) {
  if (!istObjekt(f) || !istText(f.id, 80) || !istText(f.titel, 500)) return null
  return {
    id: f.id,
    titel: f.titel,
    stelle: istText(f.stelle, 300) ? f.stelle : null,
    zweck: textOder(f.zweck, '', 1500),
    kanaele: textListe(f.kanaele, 8, 100),
    adresse: istText(f.adresse, 500) ? f.adresse : null,
    anlagen: textListe(f.anlagen),
    abschnitte: liste(f.abschnitte, 20)
      .filter((a) => istObjekt(a) && istText(a.titel, 300))
      .map((a) => ({ titel: a.titel, anzahl: Number.isFinite(a.anzahl) ? a.anzahl : 0 })),
    aufgezeichnet: f.aufgezeichnet === true,
  }
}

// Gespeicherter Stand der Akte. Nur bekannte Skripte, nur bekannte Rückfragen und Antworten. Alles andere fällt weg.
export function bereinigeAkte(a) {
  if (!istObjekt(a) || !Object.hasOwn(SATZ_SKRIPTE, a.skript) || !istText(a.satz, 500) || !istText(a.hauptId, 80)) return null
  const leistungen = {}
  for (const [id, l] of Object.entries(istObjekt(a.leistungen) ? a.leistungen : {}).slice(0, 8)) {
    const sauber = bereinigeLeistung(l)
    if (sauber && sauber.id === id) leistungen[id] = sauber
  }
  if (!leistungen[a.hauptId]) return null
  const fragen = RUECKFRAGEN[a.skript] ?? []
  const angaben = {}
  for (const frage of fragen) {
    const roh = istObjekt(a.angaben) ? a.angaben[frage.id] : null
    const option = istObjekt(roh) ? frage.optionen.find((o) => o.id === roh.optionId) : null
    if (option) angaben[frage.id] = { optionId: option.id, label: option.label, wirkung: option.wirkung.art }
  }
  return {
    skript: a.skript,
    satz: a.satz,
    aufgezeichnet: a.aufgezeichnet === true,
    nurStichwoerter: a.nurStichwoerter === true,
    treffer: liste(a.treffer, 10)
      .filter((t) => istObjekt(t) && istText(t.id, 80) && istText(t.titel, 500))
      .map((t) => ({ id: t.id, titel: t.titel, auszug: textOder(t.auszug, '', 3000), zitat: textOder(t.zitat, '', 500) })),
    hauptId: a.hauptId,
    leistungen,
    formular: bereinigeFormular(a.formular),
    formularFehler: istText(a.formularFehler, 500) ? a.formularFehler : null,
    angaben,
    wege: textListe(a.wege, 10, 80),
    wegeSichtbar: a.wegeSichtbar === true,
  }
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
  return { nachrichten: [], akte: null, brief: null }
}

export function ladeVerlauf() {
  const roh = leseSpeicher(VERLAUF_SCHLUESSEL)
  if (!roh) return leerVerlauf()
  try {
    const daten = JSON.parse(roh)
    if (!istObjekt(daten) || daten.v !== 1) return leerVerlauf()
    return { nachrichten: bereinigeNachrichten(daten.nachrichten), akte: bereinigeAkte(daten.akte), brief: bereinigeBrief(daten.brief) }
  } catch {
    return leerVerlauf()
  }
}

export function speichereVerlauf({ nachrichten, akte = null, brief = null }) {
  schreibeSpeicher(VERLAUF_SCHLUESSEL, JSON.stringify({ v: 1, nachrichten: begrenzeTurns(nachrichten), akte, brief }))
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
