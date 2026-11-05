// Skript des Gesprächs (Momente 1 und 2): Satz, dann bis zu drei Rückfragen, die die Akte sichtbar verändern.
// Alles wird nach Skriptschritt gewählt, nie nach dem Text der Eingabe: Der Text eines Knopfes ist nur Anzeige, ausgewählt
// wird über die Kennung. Reine Daten und reine Funktionen ohne React, damit man sie einzeln prüfen kann.
import { ROUTE, istBenutzbar } from '../route.js'

export const START_CHIPS = [
  { id: 'satz-alltag', label: 'Meine Mutter braucht Hilfe im Alltag', art: 'start' },
  { id: 'satz-spital', label: 'Meine Mutter wurde aus dem Spital entlassen', art: 'start' },
  { id: 'frage-pflegegeld', label: 'Was ist Pflegegeld?', art: 'start' },
]

// Satz-Skripte: Hauptleistung (aus der Suche, vom Skript gewählt, nicht aus dem Text) und ihre Rückfragen.
// Eine Rückfrage steht nur hier, wenn ihre Antwort die Akte sichtbar verändert:
//  - zustaendig: markiert die passende Stelle (Ihre Angabe)
//  - weg: nimmt eine in den Quellen als verwandt genannte Leistung auf
export const SATZ_SKRIPTE = {
  'satz-alltag': { haupt: 'pflegegeld' },
  'satz-spital': { haupt: 'medizinische_hauskrankenpflege' },
}

const WEISS_NICHT = { id: 'weiss-nicht', label: 'Das weiß ich nicht', wirkung: { art: 'keine' } }
const JA_NEIN = (weg) => [
  { id: 'ja', label: 'Ja', wirkung: { art: 'weg', leistung: weg } },
  { id: 'nein', label: 'Nein', wirkung: { art: 'keine' } },
]

export const RUECKFRAGEN = {
  'satz-alltag': [
    {
      id: 'traeger',
      text: 'Von welcher Stelle bekommt Ihre Mutter ihre Pension?',
      warum: 'Beim Pflegegeld hängt die zuständige Stelle von der Pension ab. Ihre Antwort markiert die richtige Stelle in der Akte.',
      optionen: [
        // Höchstens drei Antworten auf einmal: die vierte erscheint erst unter „Weitere Antworten“
        { id: 'pva', label: 'Pensionsversicherungsanstalt (PVA)', wirkung: { art: 'zustaendig', code: 'pva' } },
        { id: 'svs', label: 'Selbständige (SVS)', wirkung: { art: 'zustaendig', code: 'svs' } },
        WEISS_NICHT,
        { id: 'bvaeb', label: 'Beamtinnen und Beamte (BVAEB)', wirkung: { art: 'zustaendig', code: 'bvaeb' } },
      ],
    },
    {
      id: 'pflege-zuhause',
      text: 'Braucht Ihre Mutter nach dem Spital auch medizinische Pflege zu Hause, die eine Ärztin oder ein Arzt anordnet?',
      warum: 'Die Quellen nennen die medizinische Hauskrankenpflege als verwandte Leistung zum Pflegegeld. Bei „Ja“ nehme ich sie in die Akte auf.',
      optionen: JA_NEIN('medizinische_hauskrankenpflege'),
    },
    {
      id: 'einkommen',
      text: 'Hat Ihre Mutter nur ein geringes Einkommen?',
      warum: 'Die Rezeptgebührenbefreiung hängt laut Quellen vom Einkommen ab. Bei „Ja“ nehme ich sie in die Akte auf. Ob sie gilt, entscheidet die zuständige Stelle.',
      optionen: [...JA_NEIN('rezeptgebuehrenbefreiung'), WEISS_NICHT],
    },
  ],
  'satz-spital': [
    {
      id: 'reha',
      text: 'Wurde im Entlassungsbrief eine Rehabilitation oder Kur empfohlen?',
      warum: 'Die Rehabilitation ist eine eigene Leistung mit eigenem Antrag. Bei „Ja“ nehme ich sie in die Akte auf.',
      optionen: [...JA_NEIN('medizinische_rehabilitation'), WEISS_NICHT],
    },
    {
      id: 'fahrten',
      text: 'Muss Ihre Mutter regelmäßig zu Terminen oder Behandlungen fahren?',
      warum: 'Für solche Fahrten nennen die Quellen den Fahrtkostenzuschuss. Bei „Ja“ nehme ich ihn in die Akte auf; seine Voraussetzungen stehen dort.',
      optionen: JA_NEIN('fahrtkostenzuschuss'),
    },
  ],
}

export const findeFrage = (skript, frageId) => RUECKFRAGEN[skript]?.find((f) => f.id === frageId) ?? null
export const findeOption = (frage, optionId) => frage?.optionen.find((o) => o.id === optionId) ?? null

export function naechsteFrage(akte) {
  if (!akte) return null
  return (RUECKFRAGEN[akte.skript] ?? []).find((f) => !akte.angaben?.[f.id]) ?? null
}

export const fragenStand = (akte) => {
  const alle = RUECKFRAGEN[akte?.skript] ?? []
  return { gesamt: alle.length, beantwortet: alle.filter((f) => akte?.angaben?.[f.id]).length }
}

// Antwort anwenden: merkt die Angabe und nimmt bei „weg“ die Leistung in die Wege der Akte auf. Gibt eine neue Akte zurück.
export function wendeAntwortAn(akte, frageId, optionId) {
  const frage = findeFrage(akte.skript, frageId)
  const option = findeOption(frage, optionId)
  if (!frage || !option || akte.angaben?.[frageId]) return akte
  const wirkung = option.wirkung
  const wege = wirkung.art === 'weg' && !akte.wege.includes(wirkung.leistung) ? [...akte.wege, wirkung.leistung] : akte.wege
  return { ...akte, angaben: { ...akte.angaben, [frageId]: { optionId, label: option.label, wirkung: wirkung.art } }, wege }
}

// Welche Stelle die Person über eine Rückfrage gewählt hat (Code), sonst null
export function gewaehlteStelle(akte) {
  for (const frage of RUECKFRAGEN[akte?.skript] ?? []) {
    const angabe = akte.angaben?.[frage.id]
    const option = angabe && findeOption(frage, angabe.optionId)
    if (option?.wirkung.art === 'zustaendig') return option.wirkung.code
  }
  return null
}

// Eine Leistung der Akte: Titel aus den Suchtreffern oder den geladenen Einzelheiten
export const leistungsTitel = (akte, id) => akte.leistungen?.[id]?.name ?? akte.treffer?.find((t) => t.id === id)?.titel ?? id

// Was die Lotsin nach einer Antwort sagt: benennt die sichtbare Änderung in der Akte
export function reaktionAufAntwort(akte, frage, option, details = true) {
  const w = option.wirkung
  if (w.art === 'zustaendig') {
    const regel = akte.leistungen?.[akte.hauptId]?.zustaendig.find((z) => z.code === w.code)
    return `Danke. In der Akte ist jetzt ${regel?.stelle ?? option.label} als zuständige Stelle markiert (Ihre Angabe).`
  }
  if (w.art === 'weg') {
    const titel = leistungsTitel(akte, w.leistung)
    return details
      ? `Danke. Ich habe „${titel}“ in die Akte aufgenommen (Ihre Angabe). Ob sie für Sie gilt, entscheidet die zuständige Stelle.`
      : `Danke. Ich habe „${titel}“ vorgemerkt. Die Einzelheiten sind in der Aufzeichnung nicht enthalten.`
  }
  if (frage.id === 'traeger') return 'Das ist in Ordnung. Dann bleiben alle genannten Stellen in der Akte stehen.'
  return 'Danke, ich habe das notiert. In der Akte ändert sich dazu nichts.'
}

export const FERTIG_TEXT =
  'Das waren meine Fragen. Die Akte ist auf dem neuesten Stand. Haben Sie einen Entlassungsbrief? Dann bereite ich daraus einen Antrag vor.'

// Nach den Rückfragen: der Brief als nächster Schritt (der Büroklammer-Knopf unten tut dasselbe)
export const BRIEF_CHIPS = [
  { id: 'brief-ja', label: 'Beispielbrief verwenden', art: 'brief' },
  { id: 'brief-spaeter', label: 'Später', art: 'brief' },
]

// Stand der Routenlinie aus dem Stand der Akte und des Briefes. „Antrag“ ist erledigt, wenn keine Frage mehr offen ist.
export function routeZustand(akte, { briefErledigt = false, antragErledigt = false, erinnerungErledigt = false } = {}) {
  const erledigt = new Set()
  if (erinnerungErledigt) erledigt.add('erledigen')
  if (briefErledigt) erledigt.add('brief')
  if (antragErledigt) erledigt.add('antrag')
  if (akte) {
    erledigt.add('verstehen')
    if (naechsteFrage(akte) === null) erledigt.add('nachfragen')
    if (akte.wegeSichtbar) erledigt.add('wege')
  }
  // Aktuell ist die nächste Station, die es noch zu tun gibt UND die benutzbar ist (nicht eine, die erst folgt)
  const aktuellId = ROUTE.find((s) => !erledigt.has(s.id) && istBenutzbar(s))?.id ?? 'erledigen'
  return { erledigt, aktuell: ROUTE.findIndex((s) => s.id === aktuellId) }
}
