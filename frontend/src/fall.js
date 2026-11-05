// „Mein Fall“: gemerkte Quellen und eigene nächste Schritte, getrennt je Demo-Person im Browser gespeichert.
// Reine Funktionen ohne React, damit man sie einzeln prüfen kann. Es werden nur Texte gespeichert, die die Person
// selbst eingibt oder aus öffentlichen Unterlagen übernimmt; keine echten persönlichen Daten.
import { altesZitat, pruefeLesen, speicherId } from './api/normalisieren.js'
import { leseSpeicher, schreibeSpeicher } from './storage.js'

// Version im Schlüssel: v2 speichert Fundstellen (zitat, lesen) statt Datei/Seite/Prüfsumme.
const schluessel = (personId) => `sv.fall.v2.${personId}`
const schluesselV1 = (personId) => `sv.fall.v1.${personId}`

export const maxSchrittLaenge = 200

export function leererFall() {
  return { gemerkt: [], schritte: [] }
}

const istText = (wert) => typeof wert === 'string'
const istQuelle = (q) => q && istText(q.id) && istText(q.titel) && istText(q.auszug) && istText(q.zitat)
const istSchritt = (s) => s && istText(s.id) && istText(s.text) && typeof s.erledigt === 'boolean'

function nurGueltigeSchritte(daten) {
  return Array.isArray(daten.schritte) ? daten.schritte.filter(istSchritt) : []
}

// Gespeicherte Daten sind nie vertrauenswürdig (alte Version, von Hand verändert, kaputt): prüfen statt annehmen.
function ausV2(roh) {
  try {
    const daten = JSON.parse(roh)
    return {
      gemerkt: Array.isArray(daten.gemerkt)
        ? daten.gemerkt.filter(istQuelle).map((q) => {
            const lesen = pruefeLesen(q.lesen)
            return {
              id: q.id,
              titel: q.titel,
              auszug: q.auszug,
              zitat: q.zitat,
              quelleTyp: istText(q.quelleTyp) ? q.quelleTyp : null,
              lesen,
              vollstaendig: lesen === null || q.vollstaendig === true,
              naechsterOffset: Number.isInteger(q.naechsterOffset) ? q.naechsterOffset : null,
            }
          })
        : [],
      schritte: nurGueltigeSchritte(daten),
    }
  } catch {
    return leererFall()
  }
}

// Alter Eintrag: { id, titel, auszug, datei, seite, pruefsumme }. Die Prüfsumme entfällt, Schritte bleiben gleich.
export function fallV1zuV2(roh) {
  try {
    const daten = JSON.parse(roh)
    const gemerkt = []
    for (const alt of Array.isArray(daten.gemerkt) ? daten.gemerkt : []) {
      if (!alt || !istText(alt.titel) || !istText(alt.auszug) || !istText(alt.datei)) continue
      const eintrag = ausFundstelle({
        titel: alt.titel,
        auszug: alt.auszug,
        zitat: altesZitat(alt.datei, alt.seite),
        quelleTyp: 'pdf',
        lesen: null,
        vollstaendig: true,
        naechsterOffset: null,
      })
      if (!gemerkt.some((q) => q.id === eintrag.id)) gemerkt.push(eintrag)
    }
    return { gemerkt, schritte: nurGueltigeSchritte(daten) }
  } catch {
    return leererFall()
  }
}

export function ladeFall(personId) {
  const roh = leseSpeicher(schluessel(personId))
  if (roh) return ausV2(roh)

  // Noch kein v2: den alten Stand einmalig übernehmen. Ab dem Schreiben von v2 wird v1 nicht mehr gelesen.
  const alt = leseSpeicher(schluesselV1(personId))
  if (!alt) return leererFall()
  const fall = fallV1zuV2(alt)
  speichereFall(personId, fall)
  return fall
}

export function speichereFall(personId, fall) {
  schreibeSpeicher(schluessel(personId), JSON.stringify(fall))
}

// Aus einer Fundstelle (Suche oder Antwort, gleiche Form) wird ein Eintrag mit stabiler Kennung.
export function ausFundstelle(fundstelle) {
  return { ...fundstelle, id: speicherId(fundstelle) }
}

export function neueId() {
  return globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}`
}
