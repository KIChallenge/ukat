// Aufgezeichnete Antworten für den Demo-Modus. Die Auszüge in frageDaten.json sind ECHTE Treffer der Live-Suche
// (Stand 05.11.2026), die Antworten sind aber nicht live von der KI erzeugt. Die Oberfläche kennzeichnet das immer.
import daten from './frageDaten.json'

export function mockFrage(frage) {
  const text = frage.toLowerCase()
  const treffer = daten.antworten.find((eintrag) => eintrag.stichworte.some((wort) => text.includes(wort)))
  return treffer ? treffer.antwort : daten.unbekannt
}
