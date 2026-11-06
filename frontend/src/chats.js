// Unterhaltungen (Chats) je Konto, nur im Browser gespeichert. Reine Funktionen ohne React.
//
// Chat      = { id, titel, erstellt, geaendert, nachrichten: Nachricht[], plan?: Plan }   (Zeiten in ms seit 1970)
//             plan: Schrittplan aus dem Ereignis `plan` (siehe plan.js)
// Nachricht = { id, rolle: 'nutzer', text, zeit, anhaenge?: [{ id, name, art, hinweise }] }
//           | { id, rolle: 'lotse', frage, zeit, status: 'laedt'|'ok'|'fehler', daten?, demo?, fehler?, dokumente?: string[] }
//
// Wichtig: Das Backend beantwortet jede Frage für sich, es kennt den bisherigen Verlauf nicht.
import { normalisierePlan } from './plan.js'
import { leseSpeicher, schreibeSpeicher } from './storage.js'

const praefix = (kontoId) => `sv.chats.v1.${kontoId}`
const TITEL_MAX = 48
const CHATS_MAX = 100

export function neueId() {
  try {
    return crypto.randomUUID()
  } catch {
    return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
  }
}

export function titelAus(frage) {
  const text = frage.trim().replace(/\s+/g, ' ')
  return text.length > TITEL_MAX ? `${text.slice(0, TITEL_MAX - 1).trimEnd()}…` : text
}

// Eine Antwort, die beim Neuladen noch unterwegs war, kommt nie mehr an: als abgebrochen kennzeichnen.
function reparieren(chat) {
  return {
    ...chat,
    plan: normalisierePlan(chat.plan),
    nachrichten: chat.nachrichten.map((nachricht) =>
      nachricht.rolle === 'lotse' && nachricht.status === 'laedt'
        ? {
            ...nachricht,
            status: 'fehler',
            fehler: { message: 'Die Antwort wurde nicht abgeschlossen.', wiederholbar: true },
          }
        : nachricht,
    ),
  }
}

const istChat = (chat) =>
  typeof chat?.id === 'string' && typeof chat?.titel === 'string' && Array.isArray(chat?.nachrichten)

export function ladeChats(kontoId) {
  try {
    const daten = JSON.parse(leseSpeicher(praefix(kontoId)) ?? '[]')
    return Array.isArray(daten) ? daten.filter(istChat).map(reparieren).sort(neuesteZuerst) : []
  } catch {
    return []
  }
}

export function speichereChats(kontoId, chats) {
  schreibeSpeicher(praefix(kontoId), JSON.stringify(chats.slice(0, CHATS_MAX)))
}

export const neuesteZuerst = (a, b) => b.geaendert - a.geaendert

// Gruppen für die Seitenleiste wie in gängigen Chat-Apps: Heute, Gestern, Letzte 7 Tage, Älter.
export function gruppiereNachDatum(chats, jetzt = Date.now()) {
  const heute = new Date(jetzt)
  heute.setHours(0, 0, 0, 0)
  const tag = 24 * 60 * 60 * 1000
  const grenzen = [
    { titel: 'Heute', ab: heute.getTime() },
    { titel: 'Gestern', ab: heute.getTime() - tag },
    { titel: 'Letzte 7 Tage', ab: heute.getTime() - 7 * tag },
    { titel: 'Älter', ab: -Infinity },
  ]
  const gruppen = grenzen.map((grenze) => ({ titel: grenze.titel, chats: [] }))
  for (const chat of chats) {
    const index = grenzen.findIndex((grenze) => chat.geaendert >= grenze.ab)
    gruppen[index].chats.push(chat)
  }
  return gruppen.filter((gruppe) => gruppe.chats.length > 0)
}
