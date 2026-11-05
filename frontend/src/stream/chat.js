import { normalisiereFrage } from '../api/normalisieren.js'
import { leseSse } from './sse.js'

// Zustand einer gestreamten Antwort. Reine Funktionen (außer verarbeiteChat, das einen Strom liest).
// Regeln laut Schnittstellenvertrag:
//  - Die Erklärung (explanation_delta) ist nur vorläufig und steht getrennt. Nach Fehler, Abbruch, EOF oder Timeout
//    wird sie gelöscht und nie gespeichert.
//  - Erfolg heißt: ein result UND done mit ok=true. EOF ohne beides gilt als unterbrochen.
export function neuerChatZustand() {
  return {
    phase: null,
    statusText: '',
    hinweis: null,
    quellenVorlaeufig: null, // { antwort, quellen, aussagen } geprüfte Originalzitate, schon sichtbar
    erklaerungTeil: '', // vorläufiger Text der KI-Erklärung
    ergebnis: null, // endgültige Antwort (normalisiert)
    fehler: null, // { code, message }
    doneOk: false,
    fertig: false,
    unterbrochen: false,
    abgebrochen: false,
    erfolg: false,
  }
}

function lesen(daten) {
  try {
    const wert = JSON.parse(daten)
    return wert !== null && typeof wert === 'object' ? wert : null
  } catch {
    return null
  }
}

export function wendeAn(zustand, ereignis) {
  const z = { ...zustand }
  const d = lesen(ereignis.daten)
  if (d === null) {
    // Kaputte Daten sind ein Protokollfehler: wie ein Fehler behandeln
    z.fehler = { code: null, message: 'Ungültige Daten im Ereignisstrom.' }
    z.erklaerungTeil = ''
    return z
  }
  switch (ereignis.event) {
    case 'status':
      z.phase = typeof d.phase === 'string' ? d.phase : z.phase
      z.statusText = typeof d.text === 'string' ? d.text : z.statusText
      if (typeof d.hinweis === 'string') z.hinweis = d.hinweis
      break
    case 'sources':
      z.quellenVorlaeufig = normalisiereFrage(d)
      break
    case 'explanation_delta':
      // Nur anhängen, solange nichts schiefgegangen ist und noch kein Endergebnis da ist
      if (!z.fehler && !z.ergebnis && typeof d.text === 'string') z.erklaerungTeil += d.text
      break
    case 'result':
      z.ergebnis = normalisiereFrage(d)
      z.erklaerungTeil = '' // ab jetzt gilt nur noch die Erklärung im Ergebnis
      break
    case 'error':
      z.fehler = { code: d.code ?? null, message: typeof d.message === 'string' ? d.message : '' }
      z.erklaerungTeil = ''
      z.ergebnis = null
      break
    case 'done':
      z.fertig = true
      z.doneOk = d.ok === true
      if (!z.doneOk && !z.fehler) z.fehler = { code: null, message: 'Die Antwort wurde nicht abgeschlossen.' }
      if (!z.doneOk) {
        z.erklaerungTeil = ''
        z.ergebnis = null
      }
      break
    default:
      break // unbekannte Ereignisse ignorieren
  }
  return z
}

// Ende des Stroms (oder Abbruch): entscheidet, ob die Antwort gilt.
export function schliesseAb(zustand, { unterbrochen = false, abgebrochen = false } = {}) {
  const z = { ...zustand, unterbrochen, abgebrochen }
  z.erfolg = !!z.ergebnis && z.fertig && z.doneOk && !z.fehler && !unterbrochen && !abgebrochen
  if (!z.erfolg) {
    // Alles Vorläufige weg; ein Ergebnis ohne sauberes done gilt nicht
    z.erklaerungTeil = ''
    z.ergebnis = null
    if (!z.fehler && !abgebrochen) z.unterbrochen = true
  }
  return z
}

// Liest eine Response (live oder Wiedergabe) und meldet nach jedem Ereignis den neuen Zustand.
export async function verarbeiteChat(response, { onZustand, signal } = {}) {
  let zustand = neuerChatZustand()
  try {
    for await (const ereignis of leseSse(response.body, signal)) {
      zustand = wendeAn(zustand, ereignis)
      onZustand?.(zustand)
    }
  } catch (fehler) {
    if (signal?.aborted || fehler?.name === 'AbortError') return schliesseAb(zustand, { abgebrochen: true })
    return schliesseAb(zustand, { unterbrochen: true })
  }
  // Ein Abbruch beendet den Strom oft ohne Ausnahme; er gilt trotzdem als Abbruch, nicht als Ende
  if (signal?.aborted) return schliesseAb(zustand, { abgebrochen: true })
  return schliesseAb(zustand)
}
