import { stellenKurz } from '../api/normalisieren.js'
import { ersterSatz } from '../text.js'

// Wegkarten und Belege aus einer Leistung (get_benefit). Reine Funktionen.
// „Könnte passen, weil …“ zitiert den ersten Satz der Leistungsbeschreibung wörtlich. Nie „Sie haben Anspruch“.
// Ein Beleg ist die Aussage einer Voraussetzung samt ihrer Quelle (Gesetz oder Seite) und dem Stand der Beschreibung.
export function belegFuerBedingung(leistung, bedingung) {
  return {
    art: 'katalog', // Aussage im Leistungskatalog; das Gesetz oder die Seite dahinter lässt sich per „Mehr lesen“ öffnen
    titel: leistung.name,
    zitat: bedingung.zitat,
    text: bedingung.text,
    stand: leistung.stand ?? null,
    lesen: bedingung.lesen ?? null,
  }
}

export function belegeAus(leistung, max = 3) {
  return leistung.bedingungen
    .filter((b) => b.zitat)
    .slice(0, max)
    .map((b) => belegFuerBedingung(leistung, b))
}

export function wegKarte(leistung, { angabe = null, hauptleistung = false } = {}) {
  return {
    art: 'weg',
    leistungId: leistung.id,
    titel: leistung.name,
    grund: ersterSatz(leistung.zusammenfassung),
    angabe,
    hauptleistung,
    entscheidet: [...new Set(leistung.zustaendig.map((z) => stellenKurz(z.code)).filter(Boolean))],
    belege: belegeAus(leistung),
  }
}

// „Stand“ als Datum für Menschen: 2026-01-01 -> 01.01.2026
export function formatStand(stand) {
  const treffer = /^(\d{4})-(\d{2})-(\d{2})$/.exec(stand ?? '')
  return treffer ? `${treffer[3]}.${treffer[2]}.${treffer[1]}` : null
}
