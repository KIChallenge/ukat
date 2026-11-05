// Alle Aufrufe ans Backend laufen über diese Datei. So steht die Basisadresse nur an EINER Stelle.
//
// API_BASE ist leer, wenn Frontend und Backend dieselbe Domain haben:
//  - beim Entwickeln leitet der Vite-Proxy (vite.config.js) /api und /health ans Backend weiter,
//  - auf dem Server liefert dieselbe Domain beides aus.
// Nur wenn das Backend woanders liegt, VITE_API_BASE setzen (z. B. in .env.local).
// Achtung: VITE_-Variablen landen im öffentlichen Browser-Code, dort nie Geheimnisse ablegen.
const API_BASE = import.meta.env.VITE_API_BASE ?? ''

// Grenzen laut docs/frontend-api.md: query nach dem Trimmen 2 bis 500 Zeichen.
export const QUERY_MIN = 2
export const QUERY_MAX = 500

// Gemeinsame Anfrage-Funktion mit Zeitlimit. fetch() wirft bei Netzwerkfehlern, aber NICHT bei
// HTTP-Fehlern wie 422 oder 500; deshalb prüfen wir response.ok selbst und merken uns den Statuscode.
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
    throw error
  }
  return response.json()
}

// Erwartete Antwort: { status, knowledge_ready, indexed_pages, version }
export const getHealth = () => anfrage('/health')

// Erwartete Antwort: { query, hits: [{ title, excerpt, source: { document_id, filename, sha256, page } }], notice }
export const sucheLeistungen = (query, limit = 5) =>
  anfrage('/api/v1/leistungen/suche', { method: 'POST', body: { query, limit } })

// Verständliche Fehlermeldung statt technischem Text (siehe docs/frontend-api.md: Zustände und Fehler).
export function beschreibeFehler(error) {
  if (error?.name === 'TimeoutError') {
    return 'Das Backend antwortet nicht rechtzeitig.'
  }
  if (error instanceof TypeError) {
    return 'Das Backend ist nicht erreichbar. Bitte Verbindung prüfen.'
  }
  if (error?.status === 422) {
    return `Die Eingabe wurde abgelehnt. Bitte ${QUERY_MIN} bis ${QUERY_MAX} Zeichen eingeben.`
  }
  if (error?.status === 429) {
    return 'Zu viele Anfragen. Bitte kurz warten und erneut versuchen.'
  }
  if (error?.status >= 500) {
    return 'Das Backend hat ein Problem. Bitte später erneut versuchen.'
  }
  return `Das Backend meldet einen Fehler (${error?.message ?? 'unbekannt'}).`
}
