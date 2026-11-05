// Demo-Anmeldung ohne echte Authentifizierung: Das „Konto“ lebt nur in diesem Browser (localStorage).
// Es gibt weder Passwörter noch Serverkonten; das Backend kennt keine dieser Personen. Später ersetzt eine echte
// Anmeldung (z. B. ID Austria über OpenID Connect) diese Datei.
import { GAST, findePerson } from './personas.js'
import { leseSpeicher, schreibeSpeicher } from './storage.js'

const SCHLUESSEL = 'sv.konto'

// Konto = { id, name, email, personaId }. Die id bestimmt, unter welchem Schlüssel die Chats liegen: Wer sich
// mit demselben Namen (bzw. derselben E-Mail) wieder anmeldet, sieht seine Unterhaltungen wieder.
export function kontoAusEingabe(name, email = '') {
  const sauberName = name.trim().replace(/\s+/g, ' ')
  const sauberEmail = email.trim().toLowerCase()
  const schluessel = sauberEmail || sauberName.toLowerCase()
  return { id: `u:${schluessel}`, name: sauberName, email: sauberEmail, personaId: null }
}

export function kontoAusPersona(personaId) {
  const person = findePerson(personaId)
  if (!person) return null
  return { id: `p:${person.id}`, name: person.name, email: '', personaId: person.id }
}

// Persona zum Konto: Beispielpersonen bringen eigene Beispielfragen mit, alle anderen bekommen die des Gasts.
export function personaZu(konto) {
  return (konto?.personaId && findePerson(konto.personaId)) || GAST
}

export function anredeZu(konto) {
  if (!konto || konto.personaId === GAST.id) return null
  return personaZu(konto).anrede ?? konto.name
}

export function initialen(name) {
  const teile = name.trim().split(/\s+/).filter(Boolean)
  if (teile.length === 0) return '?'
  const erste = teile[0][0]
  const letzte = teile.length > 1 ? teile[teile.length - 1][0] : ''
  return `${erste}${letzte}`.toUpperCase()
}

export function leseKonto() {
  try {
    const konto = JSON.parse(leseSpeicher(SCHLUESSEL) ?? 'null')
    return typeof konto?.id === 'string' && typeof konto?.name === 'string' ? konto : null
  } catch {
    return null
  }
}

export function schreibeKonto(konto) {
  schreibeSpeicher(SCHLUESSEL, konto ? JSON.stringify(konto) : null)
}
