// Schrittplan eines Chats (Ereignis `plan` aus /api/v1/chat/stream, GET /api/v1/chat/plan). Reine Funktionen ohne React.
//
// Plan    = { version, steps: Schritt[] }
// Schritt = { id, kind, title, status, summary, ref: { benefit_id?, form_id? }, source: 'catalog'|'agent', artifacts[] }
//
// Welche Schritte es gibt, ihren Status und ihre Zusammenfassung bestimmt der Lotse (KI). Die wenigen Aktionen (Dateien)
// legt nur die Oberfläche fest. Alles andere geht direkt im Chat.

export const ARTEN = {
  klaeren: 'Angabe klären',
  leistung: 'Leistung',
  unterlagen: 'Unterlagen',
  antrag: 'Antrag',
  erledigen: 'Erledigen',
}

export const STATUS = {
  open: 'Offen',
  in_progress: 'In Arbeit',
  done: 'Erledigt',
  skipped: 'Nicht nötig',
}

const istText = (wert, max) => typeof wert === 'string' && wert.length <= max

function normalisiereDatei(datei) {
  if (!datei || !['draft_pdf', 'document'].includes(datei.type) || !istText(datei.ref, 100)) return null
  return {
    type: datei.type,
    ref: datei.ref,
    label: istText(datei.label, 80) ? datei.label : 'Datei',
    status: datei.status ?? null,
  }
}

function normalisiereSchritt(schritt) {
  if (!schritt || !istText(schritt.id, 120) || !(schritt.kind in ARTEN) || !(schritt.status in STATUS)) return null
  if (!istText(schritt.title, 120) || !schritt.title.trim()) return null
  return {
    id: schritt.id,
    kind: schritt.kind,
    title: schritt.title,
    status: schritt.status,
    summary: istText(schritt.summary, 600) ? schritt.summary : '',
    ref: {
      benefit_id: istText(schritt.ref?.benefit_id, 120) ? schritt.ref.benefit_id : null,
      form_id: istText(schritt.ref?.form_id, 120) ? schritt.ref.form_id : null,
    },
    source: schritt.source === 'agent' ? 'agent' : 'catalog',
    artifacts: Array.isArray(schritt.artifacts) ? schritt.artifacts.map(normalisiereDatei).filter(Boolean) : [],
  }
}

// Unbekanntes oder Kaputtes fällt weg, statt die Oberfläche zu stören. null = kein Plan.
export function normalisierePlan(daten) {
  if (!daten || !Array.isArray(daten.steps) || !Number.isInteger(daten.version)) return null
  const steps = daten.steps.map(normalisiereSchritt).filter(Boolean).slice(0, 8)
  return steps.length > 0 ? { version: daten.version, steps } : null
}

// Aktionen eines Schritts: nur Dateien, die es wirklich gibt bzw. die im Browser entstehen. Alles andere (erklären,
// nachfragen, als erledigt melden) geht im Chat. Erledigte oder nicht nötige Schritte zeigen nur ihre Zusammenfassung;
// ein vorhandener PDF-Entwurf bleibt herunterladbar.
export function schrittAktionen(schritt) {
  const offen = schritt.status === 'open' || schritt.status === 'in_progress'
  const aktionen = []
  const entwurf = schritt.artifacts.find((d) => d.type === 'draft_pdf')
  if (schritt.kind === 'antrag' && entwurf) {
    aktionen.push({ id: 'entwurf', label: 'PDF-Entwurf herunterladen', ref: entwurf.ref })
  }
  if (schritt.kind === 'erledigen' && offen) aktionen.push({ id: 'erinnerung', label: 'Erinnerung im Kalender' })
  return aktionen
}

// ---------- Dateien, die im Browser entstehen (keine Serverdaten, keine Namen) ----------

const zweistellig = (zahl) => String(zahl).padStart(2, '0')
const datumKompakt = (d) => `${d.getFullYear()}${zweistellig(d.getMonth() + 1)}${zweistellig(d.getDate())}`
const icsText = (text) => text.replace(/\\/g, '\\\\').replace(/;/g, '\\;').replace(/,/g, '\\,').replace(/\r?\n/g, '\\n')

// RFC 5545: Zeilen höchstens 75 Oktette, Fortsetzung mit Leerzeichen
function falten(zeile) {
  const teile = []
  let rest = zeile
  while (new TextEncoder().encode(rest).length > 75) {
    let n = 75
    while (new TextEncoder().encode(rest.slice(0, n)).length > 75) n -= 1
    teile.push(rest.slice(0, n))
    rest = ` ${rest.slice(n)}`
  }
  teile.push(rest)
  return teile.join('\r\n')
}

// Ganztägiger Termin in `tage` Tagen. Titel nur mit dem Schritttitel, ohne persönliche Angaben.
export function erinnerungIcs(schritt, { tage = 7, jetzt = new Date() } = {}) {
  const start = new Date(jetzt.getFullYear(), jetzt.getMonth(), jetzt.getDate() + tage)
  const ende = new Date(start.getFullYear(), start.getMonth(), start.getDate() + 1)
  const stempel = `${jetzt.toISOString().replace(/[-:]/g, '').slice(0, 15)}Z`
  const zeilen = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//SV-Lotse//Schrittplan//DE',
    'BEGIN:VEVENT',
    `UID:${stempel}-${Math.random().toString(36).slice(2, 10)}@sv-lotse`,
    `DTSTAMP:${stempel}`,
    `DTSTART;VALUE=DATE:${datumKompakt(start)}`,
    `DTEND;VALUE=DATE:${datumKompakt(ende)}`,
    `SUMMARY:${icsText(`SV-Lotse Erinnerung: ${schritt.title}`)}`,
    `DESCRIPTION:${icsText('Erinnerung aus dem SV-Lotsen. Keine Terminbuchung.')}`,
    'END:VEVENT',
    'END:VCALENDAR',
  ]
  return `${zeilen.map(falten).join('\r\n')}\r\n`
}

export function herunterladen(inhalt, dateiname, typ) {
  const blob = inhalt instanceof Blob ? inhalt : new Blob([inhalt], { type: typ })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = dateiname
  document.body.append(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
