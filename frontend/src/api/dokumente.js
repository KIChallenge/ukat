// Eigene Dokumente pro Konto (wie Dateianhänge in ChatGPT/Claude): Hochladen über die Büroklammer im Eingabefeld,
// Übersicht unter „Meine Dokumente“. Das Backend speichert sie beim Konto (Kopf X-SV-Nutzer), wertet sie aus und
// macht sie für den Lotsen durchsuchbar – nur für dieses Konto.
import { nutzerKopf } from './gedaechtnis.js'
import { fehlerAusAntwort } from './normalisieren.js'

const API_BASE = import.meta.env?.VITE_API_BASE ?? ''
export const MAX_BYTES = 15 * 1024 * 1024
export const ERLAUBT = '.pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png'
const MIME = { pdf: 'application/pdf', jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png' }

const STATUS = { ready: 'bereit', pending: 'laedt', failed: 'fehler', unsupported: 'fehler' }

export function normalisiereDokument(d) {
  if (!d || typeof d.document_id !== 'string') return null
  return {
    id: d.document_id,
    name: typeof d.filename === 'string' ? d.filename : 'Dokument',
    art: typeof d.type_label === 'string' ? d.type_label : 'Dokument',
    datum: typeof d.issued_at === 'string' ? d.issued_at : null,
    aussteller: typeof d.issuer === 'string' ? d.issuer : null,
    hochgeladen: typeof d.uploaded_at === 'string' ? d.uploaded_at : null,
    seiten: Number.isInteger(d.page_count) ? d.page_count : null,
    hinweise: Number.isInteger(d.facts) ? d.facts : 0,
    status: STATUS[d.extraction_status] ?? 'fehler',
  }
}

// Prüft die Datei vor dem Hochladen; liefert eine Fehlermeldung oder ''.
export function dateiProblem(datei) {
  if (!datei) return 'Bitte wählen Sie eine Datei aus.'
  const endung = datei.name?.split('.').pop()?.toLowerCase()
  if (!Object.values(MIME).includes(datei.type) && !(datei.type === '' && MIME[endung])) {
    return 'Bitte wählen Sie eine PDF-, JPEG- oder PNG-Datei.'
  }
  if (!datei.size) return 'Diese Datei ist leer.'
  if (datei.size > MAX_BYTES) return 'Die Datei ist größer als 15 MiB.'
  return ''
}

export async function ladeDokumente(kontoId) {
  const response = await fetch(`${API_BASE}/api/v1/documents/mine`, {
    headers: nutzerKopf(kontoId), credentials: 'same-origin', signal: AbortSignal.timeout(15000),
  })
  const daten = await response.json().catch(() => null)
  if (!response.ok) throw fehlerAusAntwort(response.status, daten, response.headers.get('Retry-After'))
  return (Array.isArray(daten?.documents) ? daten.documents : []).map(normalisiereDokument).filter(Boolean)
}

// Hochladen und auswerten (kann bei Fotos/Scans etwas dauern).
export async function ladeDokumentHoch(kontoId, datei, { signal } = {}) {
  const problem = dateiProblem(datei)
  if (problem) throw Object.assign(new Error(problem), { code: 'datei' })
  const endung = datei.name.split('.').pop().toLowerCase()
  const form = new FormData()
  form.append('file', datei.type ? datei : new File([datei], datei.name, { type: MIME[endung] }))
  const zeit = AbortSignal.timeout(120000)
  const response = await fetch(`${API_BASE}/api/v1/documents/mine`, {
    method: 'POST', body: form, headers: nutzerKopf(kontoId), credentials: 'same-origin',
    signal: signal ? AbortSignal.any([signal, zeit]) : zeit,
  })
  const daten = await response.json().catch(() => null)
  if (!response.ok) {
    if (response.status === 415) throw Object.assign(new Error('Dieses Dokument lässt sich nicht auswerten.'), { code: 'datei' })
    if (response.status === 413) throw Object.assign(new Error('Die Datei ist größer als 15 MiB.'), { code: 'datei' })
    throw fehlerAusAntwort(response.status, daten, response.headers.get('Retry-After'))
  }
  const dokument = normalisiereDokument(daten)
  if (!dokument) throw new Error('Die Antwort konnte nicht gelesen werden.')
  return dokument
}

export function datumText(wert) {
  if (!wert) return ''
  const iso = /^\d{4}-\d{2}-\d{2}/.test(wert) ? wert.slice(0, 10) : null
  return iso ? iso.split('-').reverse().join('.') : wert
}
