// Alle Aufrufe ans Backend laufen über diese Datei. So steht die Basisadresse nur an EINER Stelle.
//
// API_BASE ist leer, wenn Frontend und Backend dieselbe Domain haben:
//  - beim Entwickeln leitet der Vite-Proxy (vite.config.js) /api und /health ans Backend weiter,
//  - auf dem Server liefert dieselbe Domain beides aus.
// Nur wenn das Backend woanders liegt, VITE_API_BASE setzen (z. B. in .env.local).
// Achtung: VITE_-Variablen landen im öffentlichen Browser-Code, dort nie Geheimnisse ablegen.
import { mockFrage } from './mock/frage.js'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

// Grenzen laut docs/frontend-api.md: Text nach dem Trimmen 2 bis 500 Zeichen (Suche und Frage).
export const QUERY_MIN = 2
export const QUERY_MAX = 500

// Gemeinsame Anfrage-Funktion mit Zeitlimit. fetch() wirft bei Netzwerkfehlern, aber NICHT bei
// HTTP-Fehlern wie 422 oder 500; deshalb prüfen wir response.ok selbst und merken uns Statuscode
// und (bei 429) die geforderte Wartezeit aus dem Header Retry-After.
async function anfrage(path, { method = 'GET', body, timeoutMs = 10000 } = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(timeoutMs),
  })
  if (!response.ok) {
    const error = new Error(`HTTP ${response.status}`)
    error.status = response.status
    const wartezeit = Number(response.headers.get('Retry-After'))
    if (wartezeit > 0) error.retryAfter = wartezeit
    throw error
  }
  return response.json()
}

// Erwartete Antwort: { status, knowledge_ready, indexed_pages, version }
export const getHealth = () => anfrage('/health')

// Erwartete Antwort: { query, hits: [{ title, excerpt, source: { document_id, filename, sha256, page } }], notice }
export const sucheLeistungen = (query, limit = 5) =>
  anfrage('/api/v1/leistungen/suche', { method: 'POST', body: { query, limit } })

// Frage an den KI-Assistenten (Azure läuft nur auf dem Server). Erwartete Antwort siehe docs/frontend-api.md:
// { status: 'belegt' | 'nicht_belegt', antwort, quellen: [{ id, title, excerpt, source }], aussagen, modell, hinweis }
// Mit demo=true kommen aufgezeichnete Antworten (echte Auszüge), ohne Netzwerk: für Vorführungen bei Ausfall.
export async function stelleFrage(frage, { demo = false } = {}) {
  if (demo) {
    await new Promise((fertig) => setTimeout(fertig, 900)) // wirkt wie eine echte Anfrage
    return mockFrage(frage)
  }
  // Azure darf bis zu 30 s brauchen; wir geben 45 s Zeit
  return anfrage('/api/v1/frage', { method: 'POST', body: { frage }, timeoutMs: 45000 })
}

// Verständliche Fehlermeldung statt technischem Text (siehe docs/frontend-api.md: Zustände und Fehler).
// bereich 'ki' = Fragefunktion mit Azure (eigene Texte für 502/503/504), sonst allgemeines Backend.
export function beschreibeFehler(error, bereich = 'backend') {
  if (error?.name === 'TimeoutError') {
    return 'Das Backend antwortet nicht rechtzeitig. Deine Eingabe bleibt erhalten, bitte erneut versuchen.'
  }
  if (error instanceof TypeError) {
    return 'Das Backend ist nicht erreichbar. Bitte Verbindung prüfen.'
  }
  if (error?.status === 404) {
    return 'Diese Funktion ist auf dem Server noch nicht verfügbar.'
  }
  if (error?.status === 422) {
    return `Die Eingabe wurde abgelehnt. Bitte ${QUERY_MIN} bis ${QUERY_MAX} Zeichen eingeben.`
  }
  if (error?.status === 429) {
    return bereich === 'ki'
      ? 'Das gemeinsame KI-Budget ist gerade aufgebraucht. Bitte kurz warten und erneut versuchen.'
      : 'Zu viele Anfragen. Bitte kurz warten und erneut versuchen.'
  }
  if (bereich === 'ki' && error?.status === 503) {
    return 'Der KI-Dienst ist gerade nicht verfügbar. Suche und Quellen funktionieren weiterhin.'
  }
  if (bereich === 'ki' && error?.status === 502) {
    return 'Der KI-Dienst hat eine unvollständige Antwort geliefert. Bitte erneut versuchen.'
  }
  if (bereich === 'ki' && error?.status === 504) {
    return 'Der KI-Dienst hat zu lange gebraucht. Deine Frage bleibt erhalten, bitte erneut versuchen.'
  }
  if (error?.status >= 500) {
    return 'Das Backend hat ein Problem. Bitte später erneut versuchen.'
  }
  return `Das Backend meldet einen Fehler (${error?.message ?? 'unbekannt'}).`
}
