// „Mein Fall“: gemerkte Quellen und eigene nächste Schritte, getrennt je Demo-Person im Browser gespeichert.
// Reine Funktionen ohne React, damit man sie einzeln prüfen kann. Es werden nur Texte gespeichert, die die Person
// selbst eingibt oder aus öffentlichen Unterlagen übernimmt; keine echten persönlichen Daten.
import { leseSpeicher, schreibeSpeicher } from './storage.js'

// Version im Schlüssel: ändert sich das Datenformat, wird v2 verwendet und altes ignoriert statt kaputt gelesen.
const schluessel = (personId) => `sv.fall.v1.${personId}`

export const maxSchrittLaenge = 200

export function leererFall() {
  return { gemerkt: [], schritte: [] }
}

const istText = (wert) => typeof wert === 'string'
const istQuelle = (q) => q && istText(q.id) && istText(q.titel) && istText(q.auszug)
const istSchritt = (s) => s && istText(s.id) && istText(s.text) && typeof s.erledigt === 'boolean'

// Gespeicherte Daten sind nie vertrauenswürdig (alte Version, von Hand verändert, kaputt): prüfen statt annehmen.
export function ladeFall(personId) {
  const roh = leseSpeicher(schluessel(personId))
  if (!roh) return leererFall()
  try {
    const daten = JSON.parse(roh)
    return {
      gemerkt: Array.isArray(daten.gemerkt) ? daten.gemerkt.filter(istQuelle) : [],
      schritte: Array.isArray(daten.schritte) ? daten.schritte.filter(istSchritt) : [],
    }
  } catch {
    return leererFall()
  }
}

export function speichereFall(personId, fall) {
  schreibeSpeicher(schluessel(personId), JSON.stringify(fall))
}

// Aus einer Fundstelle der Suche oder einer Quelle der Antwort (gleiche Form) wird ein Eintrag.
// Kennung = Dokument + PDF-Seite: dieselbe Seite lässt sich nur einmal merken.
export function ausTreffer(treffer) {
  const { source } = treffer
  return {
    id: `${source.document_id}:${source.page}`,
    titel: treffer.title,
    auszug: treffer.excerpt,
    datei: source.filename,
    seite: source.page,
    pruefsumme: source.sha256,
  }
}

export function treffernId(treffer) {
  return `${treffer.source.document_id}:${treffer.source.page}`
}

export function neueId() {
  return globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}`
}
