// Der Weg durch die Situation: sechs Stationen. Reine Daten ohne React.
// ansicht: welche Ansicht rechts in der Akte erscheint (null = keine eigene Ansicht, die Station wirkt im Gespräch).
// fokus: Feld im Gespräch, das die Station anspringt.
// bereit: wann die Station benutzbar ist. 'immer' | 'folgt' (noch nicht gebaut, wird nur angezeigt).
export const ROUTE = [
  { id: 'verstehen', label: 'Verstehen', icon: 'route', ansicht: 'akte', bereit: 'immer' },
  { id: 'nachfragen', label: 'Nachfragen', icon: 'question', ansicht: null, fokus: 'frage', bereit: 'immer' },
  { id: 'brief', label: 'Brief', icon: 'document', ansicht: 'brief', bereit: 'immer' },
  { id: 'wege', label: 'Wege', icon: 'building', ansicht: 'akte', bereit: 'immer' },
  { id: 'antrag', label: 'Antrag', icon: 'form', ansicht: 'brief', bereit: 'immer' },
  { id: 'erledigen', label: 'Erledigen', icon: 'calendar', ansicht: 'fall', bereit: 'immer' },
]

export function istBenutzbar(station) {
  return station.bereit === 'immer'
}

// „Schritt 3 von 6: Brief“ für den Streifen auf kleinen Bildschirmen
export function streifenText(index) {
  return `Schritt ${index + 1} von ${ROUTE.length}: ${ROUTE[index].label}`
}
