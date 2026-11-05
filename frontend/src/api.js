// Alle Aufrufe ans Backend laufen über diese Datei. So steht die Basisadresse nur an EINER Stelle.
//
// API_BASE ist leer, wenn Frontend und Backend dieselbe Domain haben:
//  - beim Entwickeln leitet der Vite-Proxy (vite.config.js) /api und /health ans Backend weiter,
//  - auf dem Server liefert dieselbe Domain beides aus.
// Nur wenn das Backend woanders liegt, VITE_API_BASE setzen (z. B. in .env.local).
// Achtung: VITE_-Variablen landen im öffentlichen Browser-Code, dort nie Geheimnisse ablegen.
const API_BASE = import.meta.env.VITE_API_BASE ?? ''

// GET-Anfrage mit Zeitlimit. fetch() wirft bei Netzwerkfehlern, aber NICHT bei HTTP-Fehlern
// wie 500 oder 404; deshalb prüfen wir response.ok selbst.
export async function apiGet(path, { timeoutMs = 8000 } = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    signal: AbortSignal.timeout(timeoutMs),
  })
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`)
  }
  return response.json()
}

// Erwartete Antwort: { status, knowledge_ready, indexed_pages, version }
export const getHealth = () => apiGet('/health')

// Verständliche Fehlermeldung statt technischem Text (siehe docs/frontend-api.md: Zustände und Fehler).
export function beschreibeFehler(error) {
  if (error?.name === 'TimeoutError') {
    return 'Das Backend antwortet nicht rechtzeitig.'
  }
  if (error instanceof TypeError) {
    return 'Das Backend ist nicht erreichbar. Bitte Verbindung prüfen.'
  }
  return `Das Backend meldet einen Fehler (${error?.message ?? 'unbekannt'}).`
}
