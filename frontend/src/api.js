// Alle Aufrufe ans Backend laufen über diese Datei. So steht die Basisadresse nur an EINER Stelle.
// Die Antworten werden in api/normalisieren.js in die interne Form gebracht; Komponenten sehen nur diese.
//
// API_BASE ist leer, wenn Frontend und Backend dieselbe Domain haben:
//  - beim Entwickeln leitet der Vite-Proxy (vite.config.js) /api und /health ans Backend weiter,
//  - auf dem Server liefert dieselbe Domain beides aus.
// Nur wenn das Backend woanders liegt, VITE_API_BASE setzen (z. B. in .env.local).
// Achtung: VITE_-Variablen landen im öffentlichen Browser-Code, dort nie Geheimnisse ablegen.
import {
  fehlerAusAntwort,
  normalisiereFrage,
  normalisiereHealth,
  normalisiereLesen,
  normalisiereStatistik,
  normalisiereSuche,
} from './api/normalisieren.js'
import { mockFrage } from './mock/frage.js'
import { mitSitzungsToken } from './api/sitzung.js'
import { sprachFelder } from './sprache.js'

export { SUCHE_MAX_BYTES, darfWiederholen, speicherId, utf8Bytes } from './api/normalisieren.js'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

// Frage: Text nach dem Trimmen 2 bis 500 Zeichen. Suche: mindestens 2 Zeichen, höchstens SUCHE_MAX_BYTES Bytes.
export const QUERY_MIN = 2
export const QUERY_MAX = 500

// Das Backend bricht Werkzeuge nach 30 s ab (504); wir warten etwas länger, damit seine Antwort noch ankommt.
const WERKZEUG_TIMEOUT_MS = 35000

// Gemeinsame Anfrage-Funktion mit Zeitlimit. fetch() wirft bei Netzwerkfehlern, aber NICHT bei
// HTTP-Fehlern wie 422 oder 500; deshalb prüfen wir response.ok selbst.
// POST-Aufrufe laufen über mitSitzungsToken: Hat der Browser eine Demo-Sitzung, braucht das Backend das CSRF-Token,
// sonst antwortet es mit 403 (siehe api/sitzung.js).
async function anfrage(path, { method = 'GET', body, timeoutMs = 10000 } = {}) {
  const senden = (extraHeaders = {}) =>
    fetch(`${API_BASE}${path}`, {
      method,
      headers: { ...(body ? { 'Content-Type': 'application/json' } : {}), ...extraHeaders },
      body: body ? JSON.stringify(body) : undefined,
      credentials: 'same-origin',
      signal: AbortSignal.timeout(timeoutMs),
    })
  const response = method === 'GET' ? await senden() : await mitSitzungsToken(senden)
  if (!response.ok) {
    const fehlerText = await response.json().catch(() => null)
    throw fehlerAusAntwort(response.status, fehlerText, response.headers.get('Retry-After'))
  }
  return response.json()
}

export const getHealth = () => anfrage('/health').then(normalisiereHealth)

export const getStatistik = () => anfrage('/api/v1/statistik').then(normalisiereStatistik)

// Solange search_knowledge auf dem Server fehlt (404), nutzen wir die alte Suche (nur PDF-Quellen). Die Entscheidung
// gilt bis zum Neuladen der App, danach wird der neue Weg wieder probiert.
let nurAlteSuche = false

export async function sucheWissen(query, limit = 5) {
  if (!nurAlteSuche) {
    try {
      const antwort = await anfrage('/api/v1/tools/search_knowledge', {
        method: 'POST',
        body: { query, limit },
        timeoutMs: WERKZEUG_TIMEOUT_MS,
      })
      return normalisiereSuche(antwort)
    } catch (fehler) {
      if (fehler.status !== 404) throw fehler
      nurAlteSuche = true
    }
  }
  return normalisiereSuche(await anfrage('/api/v1/leistungen/suche', { method: 'POST', body: { query, limit } }))
}

// „Mehr lesen“: ruft genau das vom Server genannte Werkzeug mit args auf. Weitere Fenster: args + offset aus dem
// next_offset der letzten Antwort (das macht die Komponente). bekannterText = bereits angezeigter Text.
export async function leseMehr(lesen, args, bekannterText = '') {
  const antwort = await anfrage(`/api/v1/tools/${encodeURIComponent(lesen.tool)}`, {
    method: 'POST',
    body: args,
    timeoutMs: WERKZEUG_TIMEOUT_MS,
  })
  return normalisiereLesen(antwort, bekannterText)
}

// Frage an den KI-Assistenten (Azure läuft nur auf dem Server), Form siehe normalisiereFrage.
// Mit demo=true kommen aufgezeichnete Antworten (echte Auszüge), ohne Netzwerk: für Vorführungen bei Ausfall.
export async function stelleFrage(frage, { demo = false, sprachwahl } = {}) {
  if (demo) {
    await new Promise((fertig) => setTimeout(fertig, 900)) // wirkt wie eine echte Anfrage
    return normalisiereFrage(mockFrage(frage))
  }
  // Das Backend sucht zuerst (bis 30 s) und fragt dann Azure (bis 30 s); wir warten etwas länger als beides zusammen
  return normalisiereFrage(await anfrage('/api/v1/frage', { method: 'POST', body: { frage, ...sprachFelder(sprachwahl) },
    timeoutMs: 65000 }))
}

// Verständliche Texte zu den Fehlercodes der Werkzeuge. Vor dem Status prüfen: Eine 503 aus der Suche ist kein
// Ausfall des KI-Dienstes, auch wenn sie bei einer Frage auftritt.
const TEXT_ZU_CODE = {
  invalid_arguments: 'Die Eingabe wurde abgelehnt. Bitte den Text kürzen oder ändern.',
  not_found: 'Diese Stelle wurde nicht gefunden.',
  search_unavailable: 'Die Quellensuche ist gerade nicht verfügbar. Ihre Eingabe bleibt erhalten, bitte später erneut versuchen.',
  deadline_exceeded: 'Die Quellensuche hat zu lange gebraucht. Ihre Eingabe bleibt erhalten, bitte erneut versuchen.',
  result_budget_exceeded: 'Das Ergebnis ist zu umfangreich und kann nicht angezeigt werden.',
  internal_error: 'Das Backend hat ein Problem. Bitte später erneut versuchen.',
  session_unavailable: 'Der Chat konnte nicht gewechselt werden. Ihre Eingabe bleibt erhalten, bitte erneut versuchen.',
  // Streaming (eigene Codes der Oberfläche)
  gestoppt: 'Antwort gestoppt.',
  unterbrochen: 'Die Antwort wurde unterbrochen. Bitte erneut versuchen.',
}

// Verständliche Fehlermeldung statt technischem Text (siehe docs/frontend-api.md: Zustände und Fehler).
// bereich 'ki' = Fragefunktion mit Azure (eigene Texte für 502/503/504), sonst allgemeines Backend.
export function beschreibeFehler(error, bereich = 'backend') {
  if (error?.name === 'TimeoutError') {
    return 'Das Backend antwortet nicht rechtzeitig. Ihre Eingabe bleibt erhalten, bitte erneut versuchen.'
  }
  if (error instanceof TypeError) {
    return 'Das Backend ist nicht erreichbar. Bitte Verbindung prüfen.'
  }
  if (TEXT_ZU_CODE[error?.code]) {
    return TEXT_ZU_CODE[error.code]
  }
  if (error?.status === 404) {
    return 'Diese Funktion ist auf dem Server noch nicht verfügbar.'
  }
  if (error?.status === 409) {
    return 'Es läuft bereits eine Antwort. Bitte warten oder die laufende Antwort stoppen.'
  }
  if (error?.status === 401) {
    return 'Die Sitzung ist abgelaufen. Bitte erneut versuchen.'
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
    return 'Der KI-Dienst hat zu lange gebraucht. Ihre Frage bleibt erhalten, bitte erneut versuchen.'
  }
  if (error?.status >= 500) {
    return 'Das Backend hat ein Problem. Bitte später erneut versuchen.'
  }
  return `Das Backend meldet einen Fehler (${error?.message ?? 'unbekannt'}).`
}
