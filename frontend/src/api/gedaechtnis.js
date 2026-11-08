// Gedächtnis pro Konto (wie „Erinnerungen“ in ChatGPT/Claude): kurze Angaben über die Person, die der Lotse sich
// über alle Chats hinweg merkt. Das Konto wird über den Kopf X-SV-Nutzer erkannt (URL-kodiert wegen Umlauten).
import { fehlerAusAntwort } from './normalisieren.js'

const API_BASE = import.meta.env?.VITE_API_BASE ?? ''

export const nutzerKopf = (kontoId) => (kontoId ? { 'X-SV-Nutzer': encodeURIComponent(kontoId) } : {})

async function anfrage(kontoId, path, { method = 'GET', body, timeoutMs = 15000 } = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    method,
    headers: { ...(body ? { 'Content-Type': 'application/json' } : {}), ...nutzerKopf(kontoId) },
    body: body ? JSON.stringify(body) : undefined,
    credentials: 'same-origin',
    signal: AbortSignal.timeout(timeoutMs),
  })
  const daten = await response.json().catch(() => null)
  if (!response.ok) throw fehlerAusAntwort(response.status, daten, response.headers.get('Retry-After'))
  return daten
}

export function normalisiereGedaechtnis(daten) {
  const eintraege = Array.isArray(daten?.eintraege) ? daten.eintraege : []
  return {
    eintraege: eintraege
      .filter((e) => typeof e?.text === 'string' && e.text.trim() !== '')
      .map((e) => ({ id: e.id, text: e.text })),
    zusammenfassung: typeof daten?.zusammenfassung === 'string' ? daten.zusammenfassung : null,
  }
}

export async function ladeGedaechtnis(kontoId) {
  return normalisiereGedaechtnis(await anfrage(kontoId, '/api/v1/memory', { timeoutMs: 30000 }))
}

// Änderung in eigenen Worten („Ich bin nach Linz gezogen“); ein KI-Modell setzt sie mit Werkzeugen um.
export async function bearbeiteGedaechtnis(kontoId, anweisung) {
  const daten = await anfrage(kontoId, '/api/v1/memory/edit', { method: 'POST', body: { anweisung }, timeoutMs: 60000 })
  return { ...normalisiereGedaechtnis(daten), antwort: typeof daten?.antwort === 'string' ? daten.antwort : '' }
}

export async function loescheGedaechtnis(kontoId) {
  await anfrage(kontoId, '/api/v1/memory', { method: 'DELETE' })
}

// Kreuz neben einem Eintrag: genau diese Angabe löschen (Datenschutz), ohne KI-Aufruf.
export async function vergissEintrag(kontoId, id) {
  return normalisiereGedaechtnis(await anfrage(kontoId, `/api/v1/memory/${encodeURIComponent(id)}`, { method: 'DELETE' }))
}
