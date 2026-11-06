// Gesprächsgedächtnis und Streaming über die Demo-Sitzung des Backends (ohne Login, siehe docs/frontend-api.md,
// „No-login demo chat“). Das Backend setzt ein HttpOnly-Cookie; dazu kommt ein CSRF-Token, das NUR hier im Speicher
// liegt (nie in localStorage, URL oder Logs). Nach dem Neuladen holt GET /api/v1/demo/session ein neues Token.
//
// Eine Sitzung gehört einem Konto; darin hat jeder Chat sein eigenes Gespräch (Verlauf, Schrittplan, Formularstand).
// Wechselt man den Chat, parkt das Backend das bisherige Gespräch und holt das des anderen Chats zurück
// (PUT /api/v1/demo/chat). Hochgeladene Dokumente und PDF-Entwürfe bleiben dabei erhalten. Nur Abmelden und
// „Alle Chats löschen“ beenden die Sitzung samt Dokumenten; ein anderes Konto bekommt immer eine neue Sitzung.
import { leseSpeicher, schreibeSpeicher } from '../storage.js'
import { leseEreignisse } from './sse.js'
import { fehlerAusAntwort, normalisiereHealth } from './normalisieren.js'
import { nutzerKopf } from './gedaechtnis.js'
import { sprachFelder } from '../sprache.js'

const API_BASE = import.meta.env?.VITE_API_BASE ?? ''
const BESITZER = 'sv.sitzung.besitzer'

let csrf = null
let verfuegbar = null // null = noch nicht geprüft

async function anfrage(path, { method = 'GET', body, mitCsrf = false } = {}) {
  const headers = {}
  if (body) headers['Content-Type'] = 'application/json'
  if (mitCsrf && csrf) headers['X-CSRF-Token'] = csrf
  const response = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
    credentials: 'same-origin',
    signal: AbortSignal.timeout(15000),
  })
  const daten = await response.json().catch(() => null)
  if (!response.ok) throw fehlerAusAntwort(response.status, daten, response.headers.get('Retry-After'))
  return daten
}

// Streaming gibt es nur, wenn der Server die Demo eingeschaltet hat (/health.demo_enabled). Sonst bleibt die App
// beim zustandslosen POST /api/v1/frage. Ein Fehlschlag der Prüfung wird nicht gemerkt, sondern später wiederholt.
export async function streamingVerfuegbar() {
  if (verfuegbar !== null) return verfuegbar
  try {
    const response = await fetch(`${API_BASE}/health`, { signal: AbortSignal.timeout(10000) })
    if (!response.ok) return false
    verfuegbar = normalisiereHealth(await response.json()).demo
    return verfuegbar
  } catch {
    return false
  }
}

export function streamingAbschalten() {
  verfuegbar = false
}

async function starteSitzung() {
  const daten = await anfrage('/api/v1/demo/session', { method: 'POST', body: { synthetic_only: true } })
  csrf = daten?.csrf_token ?? null
}

// true = Cookie gültig (CSRF erneuert), false = keine oder abgelaufene Sitzung
async function ladeSitzung() {
  try {
    const daten = await anfrage('/api/v1/demo/session')
    csrf = daten?.csrf_token ?? null
    return csrf !== null
  } catch (fehler) {
    if (fehler.status === 401) {
      csrf = null
      return false
    }
    throw fehler
  }
}

// Leert das Gedächtnis im Backend (Verlauf, Cookie). Ohne Sitzung ist nichts zu tun.
async function beendeSitzung() {
  if (csrf === null && !(await ladeSitzung())) return
  try {
    await anfrage('/api/v1/demo/session', { method: 'DELETE', mitCsrf: true })
  } catch (fehler) {
    if (fehler.status !== 401) throw fehler
  } finally {
    csrf = null
  }
}

// Gespeichert ist „konto|chat“. Chat-ids enthalten kein „|“, Konto-ids eventuell schon.
function leseBesitzer() {
  const wert = leseSpeicher(BESITZER)
  if (typeof wert !== 'string' || !wert.includes('|')) return { konto: null, chat: null }
  const trenner = wert.lastIndexOf('|')
  return { konto: wert.slice(0, trenner), chat: wert.slice(trenner + 1) }
}

// Sorgt dafür, dass die Sitzung dem Konto gehört und das Gespräch von `chat` aktiv ist (siehe oben).
// Private Arbeitsbereiche prüfen beim Öffnen auch ein noch im Speicher liegendes Token.
// Ein Serverfehler hier betrifft die Sitzung, nicht den KI-Dienst: eigener Code, damit die Oberfläche bei einer 503
// nicht „KI-Dienst nicht verfügbar“ meldet. Status (und z. B. 429 mit Retry-After) bleiben erhalten.
export async function sitzungFuer(konto, chat, { pruefen = false } = {}) {
  try {
    const aktiv = pruefen ? await ladeSitzung() : csrf !== null || (await ladeSitzung())
    const vorher = leseBesitzer()
    if (aktiv && vorher.konto === konto && vorher.chat === chat) return
    const eigene = aktiv && vorher.konto === konto
    if (aktiv && !eigene) await beendeSitzung()
    if (!eigene) await starteSitzung()
    await anfrage('/api/v1/demo/chat', { method: 'PUT', body: { chat }, mitCsrf: true })
    schreibeSpeicher(BESITZER, `${konto}|${chat}`)
  } catch (fehler) {
    if (fehler?.status >= 500) fehler.code = 'session_unavailable'
    throw fehler
  }
}

// Beim Löschen eines Chats: nur sein Gespräch im Backend löschen, Dokumente und Entwürfe bleiben.
export async function chatVergessen(konto, chat) {
  if (verfuegbar === false || leseBesitzer().konto !== konto) return
  if (csrf === null && !(await ladeSitzung())) return
  if (leseBesitzer().chat === chat) schreibeSpeicher(BESITZER, `${konto}|`)
  await anfrage(`/api/v1/demo/chat/${encodeURIComponent(chat)}`, { method: 'DELETE', mitCsrf: true })
}

// Beim Abmelden oder „Alle Chats löschen“: Sitzung samt Gedächtnis, Dokumenten und Entwürfen im Backend löschen.
export async function sitzungVerwerfen() {
  schreibeSpeicher(BESITZER, null)
  if (verfuegbar === false) return
  await beendeSitzung()
}

// Für die übrigen POST-Aufrufe (Werkzeuge wie „Mehr lesen“, Suche, Frage): Hat der Browser eine Demo-Sitzung (Cookie),
// verlangt das Backend bei jedem POST das CSRF-Token. senden(headers) bekommt das Token aus dem Speicher.
// 403 = Token fehlt oder ist veraltet (z. B. nach Neuladen) -> einmal neu holen und wiederholen. Gibt es gar keine
// Sitzung, bleibt die ursprüngliche Antwort: Ohne Cookie wird hier nie eine Sitzung angelegt.
// 401 = Sitzung lief während dieser Seite ab -> neue Sitzung (ohne Gedächtnis), einmal wiederholen.
// Private Upload-/Formularaktionen setzen erneuernBei401=false: keine alten Werte
// stillschweigend in eine neue Sitzung übertragen; die Oberfläche fordert erneutes Öffnen.
export async function mitSitzungsToken(senden, { erneuernBei401 = true } = {}) {
  const kopf = () => (csrf ? { 'X-CSRF-Token': csrf } : {})
  const hatteToken = csrf !== null
  let response = await senden(kopf())
  if (response.status === 403) {
    if (await ladeSitzung()) response = await senden(kopf())
  } else if (response.status === 401 && hatteToken && erneuernBei401) {
    csrf = null
    await starteSitzung()
    response = await senden(kopf())
  }
  return response
}

// Startet POST /api/v1/chat/stream und liefert die Ereignisse. Vor dem Streamen: 403 = CSRF veraltet (z. B. anderer
// Tab hat neu geladen) -> Token neu holen; 401 = Sitzung abgelaufen -> neue Sitzung (ohne Gedächtnis). Je ein Versuch.
// nutzer: Konto-id; damit liest und ergänzt der Lotse das Gedächtnis dieses Kontos.
// sprachwahl: { sprache: 'auto' | Code, leicht } – siehe sprache.js; ohne Wahl antwortet der Lotse in der Sprache der Frage.
export async function streameFrage(frage, { signal, nutzer, dokumente = [], sprachwahl }) {
  const senden = () =>
    fetch(`${API_BASE}/api/v1/chat/stream`, {
      method: 'POST',
      signal,
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf ?? '', ...nutzerKopf(nutzer) },
      body: JSON.stringify({ frage, ...(dokumente.length ? { dokumente } : {}), ...sprachFelder(sprachwahl) }),
    })

  let response = await senden()
  if (response.status === 403) {
    if (!(await ladeSitzung())) await starteSitzung()
    response = await senden()
  } else if (response.status === 401) {
    await starteSitzung()
    response = await senden()
  }
  if (!response.ok) {
    const daten = await response.json().catch(() => null)
    throw fehlerAusAntwort(response.status, daten, response.headers.get('Retry-After'))
  }
  if (!response.body) {
    const fehler = new Error('Kein Antwortstrom.')
    fehler.code = 'unterbrochen'
    throw fehler
  }
  return leseEreignisse(response.body)
}

// PDF-Entwurf eines Antrags (GET /api/v1/drafts/{ref}/pdf). Das Demo-Cookie weist die Sitzung aus; GET braucht kein
// CSRF-Token. Liefert ein Blob oder wirft einen Fehler mit status.
export async function ladeEntwurf(ref) {
  const response = await fetch(`${API_BASE}/api/v1/drafts/${encodeURIComponent(ref)}/pdf`, {
    credentials: 'same-origin',
    signal: AbortSignal.timeout(20000),
  })
  if (!response.ok) {
    const daten = await response.json().catch(() => null)
    throw fehlerAusAntwort(response.status, daten, response.headers.get('Retry-After'))
  }
  return response.blob()
}
