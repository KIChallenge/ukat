// „Erinnerung“ (keine Terminbuchung): erzeugt im Browser eine .ics-Datei und einen Google-Kalender-Link.
// Reine Funktionen ohne React. Der Titel ist immer allgemein: kein Name, keine Leistung, keine Gesundheitsangabe.
// Nichts wird an einen Server gesendet; nur wenn die Person den Google-Link öffnet, geht der allgemeine Titel an Google.

export const ERINNERUNG_SCHRITT = 'Erinnerung im Kalender eintragen' // Eintrag in „Mein Fall“

export const NOTIZEN = [
  { id: 'unterlagen', text: 'Unterlagen zusammenstellen' },
  { id: 'antrag', text: 'Antrag bei der zuständigen Stelle abgeben' },
  { id: 'rueckfrage', text: 'Rückfrage bei der Stelle' },
]

const zwei = (n) => String(n).padStart(2, '0')
const tagText = (d) => `${d.getFullYear()}-${zwei(d.getMonth() + 1)}-${zwei(d.getDate())}`

// Vorgabe: heute in 7 Tagen (Ortszeit)
export function standardDatum(heute = new Date()) {
  const d = new Date(heute.getFullYear(), heute.getMonth(), heute.getDate() + 7)
  return tagText(d)
}

export const heuteText = (heute = new Date()) => tagText(heute)

// „2026-11-12“ gültig und nicht in der Vergangenheit?
export function pruefeDatum(text, heute = new Date()) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text ?? '')
  if (!m) return false
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]))
  if (d.getFullYear() !== Number(m[1]) || d.getMonth() !== Number(m[2]) - 1 || d.getDate() !== Number(m[3])) return false
  return text >= heuteText(heute)
}

const kompakt = (text) => text.replaceAll('-', '') // 2026-11-12 -> 20261112
function folgetag(text) {
  const [j, m, t] = text.split('-').map(Number)
  return tagText(new Date(j, m - 1, t + 1))
}

export const notizText = (id) => NOTIZEN.find((n) => n.id === id)?.text ?? null

// Allgemeiner Titel, immer gleich aufgebaut
export const titel = (notizId) => `SV-Lotse Erinnerung: ${notizText(notizId) ?? NOTIZEN[0].text}`
const BESCHREIBUNG = 'Erinnerung aus dem SV-Lotse-Prototyp. Keine Terminbuchung.'

// iCalendar-Text maskieren: Backslash, Semikolon, Komma, Zeilenumbruch
export const maskiere = (text) => text.replaceAll('\\', '\\\\').replaceAll(';', '\\;').replaceAll(',', '\\,').replace(/\r?\n/g, '\\n')

// Zeilen länger als 75 Byte werden gefaltet (Fortsetzung beginnt mit einem Leerzeichen); nie mitten in einem UTF-8-Zeichen
export function falte(zeile) {
  const kodiert = new TextEncoder()
  const teile = []
  let aktuell = ''
  let bytes = 0
  for (const zeichen of zeile) {
    const n = kodiert.encode(zeichen).length
    const grenze = teile.length === 0 ? 75 : 74 // die Fortsetzungszeile beginnt mit einem Leerzeichen
    if (bytes + n > grenze) {
      teile.push(aktuell)
      aktuell = ''
      bytes = 0
    }
    aktuell += zeichen
    bytes += n
  }
  teile.push(aktuell)
  return teile.join('\r\n ')
}

const stempel = (d) =>
  `${d.getUTCFullYear()}${zwei(d.getUTCMonth() + 1)}${zwei(d.getUTCDate())}T${zwei(d.getUTCHours())}${zwei(d.getUTCMinutes())}${zwei(d.getUTCSeconds())}Z`

// Ganztägiger Termin am gewählten Tag. Gibt den Text der Datei zurück (Zeilenende CRLF, UTF-8).
export function baueIcs({ datum, notizId, jetzt = new Date(), kennung = null }) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(datum)) throw new Error('Ungültiges Datum')
  const id = kennung ?? globalThis.crypto?.randomUUID?.() ?? `${jetzt.getTime()}`
  const zeilen = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//SV-Lotse Prototyp//Erinnerung//DE',
    'CALSCALE:GREGORIAN',
    'METHOD:PUBLISH',
    'BEGIN:VEVENT',
    `UID:${id}@sv-lotse.invalid`,
    `DTSTAMP:${stempel(jetzt)}`,
    `DTSTART;VALUE=DATE:${kompakt(datum)}`,
    `DTEND;VALUE=DATE:${kompakt(folgetag(datum))}`,
    `SUMMARY:${maskiere(titel(notizId))}`,
    `DESCRIPTION:${maskiere(BESCHREIBUNG)}`,
    'TRANSP:TRANSPARENT',
    'END:VEVENT',
    'END:VCALENDAR',
  ]
  return `${zeilen.map(falte).join('\r\n')}\r\n`
}

export function googleLink({ datum, notizId }) {
  const q = new URLSearchParams({
    action: 'TEMPLATE',
    text: titel(notizId),
    dates: `${kompakt(datum)}/${kompakt(folgetag(datum))}`,
    details: BESCHREIBUNG,
  })
  return `https://calendar.google.com/calendar/render?${q.toString()}`
}
