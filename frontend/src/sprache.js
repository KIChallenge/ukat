import { leseSpeicher, schreibeSpeicher } from './storage.js'

// Antwortsprache und Leichte Sprache für den Lotsen. „Automatisch“ schickt keine Sprache: Das Backend antwortet dann
// in der Sprache, in der man schreibt (docs/frontend-api.md). Die geprüften Zitate bleiben deutsche Originale.
export const SPRACHEN = [
  { code: 'auto', label: 'Automatisch' },
  { code: 'de', label: 'Deutsch' },
  { code: 'en', label: 'English' },
  { code: 'tr', label: 'Türkçe' },
  { code: 'uk', label: 'Українська' },
  { code: 'bs', label: 'Bosanski' },
  { code: 'hr', label: 'Hrvatski' },
  { code: 'sr', label: 'Srpski' },
  { code: 'ar', label: 'العربية' },
]
const CODES = new Set(SPRACHEN.map((s) => s.code))
const SCHLUESSEL = 'sv.sprachwahl'
export const STANDARD_WAHL = Object.freeze({ sprache: 'auto', leicht: false })

export function pruefeWahl(wahl) {
  return {
    sprache: CODES.has(wahl?.sprache) ? wahl.sprache : 'auto',
    leicht: wahl?.leicht === true,
  }
}

export function ladeSprachwahl() {
  try {
    return pruefeWahl(JSON.parse(leseSpeicher(SCHLUESSEL) ?? 'null'))
  } catch {
    return { ...STANDARD_WAHL }
  }
}

export function speichereSprachwahl(wahl) {
  schreibeSpeicher(SCHLUESSEL, JSON.stringify(pruefeWahl(wahl)))
}

// Felder für POST /api/v1/chat/stream und /api/v1/frage: nur, was die Person wirklich gewählt hat.
export function sprachFelder(wahl) {
  const { sprache, leicht } = pruefeWahl(wahl)
  return { ...(sprache !== 'auto' ? { sprache } : {}), ...(leicht ? { leichte_sprache: true } : {}) }
}
