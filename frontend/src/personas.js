// Demo-Personen für die Demo-Anmeldung. Alles frei erfunden, keine echten Daten, keine Sozialversicherungsnummern.
// Die Anmeldung läuft nur im Browser (das Backend kennt keine Konten); gespeichert wird nur die Personen-ID.
// Später: echte Anmeldung (z. B. ID Austria über OpenID Connect) ersetzt diese Datei.
//
// beispiele: Suchbegriffe, die im aktuellen Wissensbestand Treffer liefern (am 5.11. mit dem Live-Backend geprüft).
export const PERSONAS = [
  {
    id: 'lena',
    anrede: 'Frau Berger',
    name: 'Lena Berger',
    avatar: '👩',
    kurz: '47 · Tochter von Anna Berger (fiktiv)',
    situation: 'Ihre Mutter Anna wurde gerade aus dem Spital entlassen und braucht jetzt Unterstützung.',
    begruessung: 'Guten Tag, Frau Berger! Hier finden Sie Unterlagen rund um Pflege und Unterstützung.',
    beispiele: ['Pflegegeld', 'Pflege', 'Heilbehelf'],
    fragen: ['Wie beantrage ich eine Kur oder Rehabilitation?', 'Was ist Rehabilitationsgeld?'],
    schritte: ['Zuständige Stelle für den Antrag klären', 'Notwendige Unterlagen zusammenstellen', 'Beratungstermin vereinbaren'],
  },
  {
    id: 'maria',
    anrede: 'Frau Beispiel',
    name: 'Maria Beispiel',
    avatar: '👵',
    kurz: '78 · nach dem Spitalsaufenthalt',
    situation: 'Sie hat einen Entlassungsbrief bekommen, darin wird eine Rehabilitation empfohlen.',
    begruessung: 'Guten Tag, Frau Beispiel! Hier finden Sie Informationen zu Reha und nächsten Schritten.',
    beispiele: ['Rehabilitation', 'Heilbehelf', 'Spital'],
    fragen: ['Was ist Rehabilitationsgeld?', 'Wie beantrage ich eine Kur oder Rehabilitation?'],
    schritte: ['Entlassungsbrief bereithalten', 'Beim Sozialversicherungsträger nach dem Antrag für die Rehabilitation fragen', 'Unterlagen für den Antrag zusammenstellen'],
  },
  {
    id: 'sabine',
    anrede: 'Frau Novak',
    name: 'Sabine Novak',
    avatar: '👩‍👧',
    kurz: '34 · Mutter von Luca (4)',
    situation: 'Sie möchte wissen, welche Angebote und Leistungen es für Familien gibt.',
    begruessung: 'Guten Tag, Frau Novak! Hier finden Sie Unterlagen für sich und Luca.',
    beispiele: ['Kinderbetreuungsgeld', 'Mutter-Kind-Pass', 'Impfung'],
    fragen: ['Welche Vorsorgeuntersuchungen gibt es?', 'Wie hoch ist das Kinderbetreuungsgeld?'],
    schritte: ['Passende Leistungen für Familien in den Quellen prüfen', 'Benötigte Unterlagen sammeln', 'Termine im Kalender eintragen'],
  },
  {
    id: 'olena',
    anrede: 'Frau Kovalenko',
    name: 'Olena Kovalenko',
    avatar: '🧑',
    kurz: '39 · möchte etwas für ihre Gesundheit tun',
    situation: 'Sie interessiert sich für Vorsorge und Gesundheitsangebote.',
    begruessung: 'Guten Tag, Frau Kovalenko! Hier finden Sie Informationen zu Vorsorge und Gesundheit.',
    beispiele: ['Vorsorgeuntersuchung', 'Impfung', 'Kur'],
    fragen: ['Welche Vorsorgeuntersuchungen gibt es?', 'Wie beantrage ich eine Kur oder Rehabilitation?'],
    schritte: ['Angebote zur Vorsorge ansehen', 'Termin für eine Vorsorgeuntersuchung planen', 'Fragen für den Arztbesuch notieren'],
  },
]

// Ohne Anmeldung weiterarbeiten: ein neutraler Gast.
export const GAST = {
  id: 'gast',
  name: 'Gast',
  avatar: '🙂',
  kurz: 'ohne Anmeldung',
  situation: '',
  begruessung: 'Willkommen! Suchen Sie nach Leistungen und Unterlagen.',
  beispiele: ['Rehabilitation', 'Krankengeld', 'Kur', 'Zahnersatz'],
  fragen: ['Was ist Rehabilitationsgeld?', 'Welche Vorsorgeuntersuchungen gibt es?'],
  schritte: ['Passende Leistung auswählen', 'Unterlagen sammeln', 'Zuständige Stelle kontaktieren'],
}

// Einstiege wie im Gespräch: Lebenslagen, auf die der Lotse mit Rückfragen antwortet, und eine klare Sachfrage.
export const STANDARD_FRAGEN = [
  'Meine Mutter braucht Hilfe im Alltag',
  'Ich habe einen Entlassungsbrief bekommen',
  'Ich möchte etwas für meine Gesundheit tun',
  'Was ist Pflegegeld?',
]

// Beispielfragen auf der Willkommensseite: zuerst die der Person, die Standardfragen füllen nur auf.
export function willkommenFragen(persona, anzahl = 4) {
  return [...new Set([...(persona?.fragen ?? []), ...STANDARD_FRAGEN])].slice(0, anzahl)
}

// Kurze Zeile zur Lage der Person, nur aus vorhandenen Feldern; leer ohne Situation (z. B. Gast).
export function personaZeile(persona) {
  if (!persona?.situation) return ''
  return [[persona.name, persona.kurz].filter(Boolean).join(', '), persona.situation].filter(Boolean).join(' – ')
}

export function findePerson(id) {
  return PERSONAS.find((person) => person.id === id) ?? (id === GAST.id ? GAST : null)
}
