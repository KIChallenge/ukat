import { createContext, useContext, useEffect, useState } from 'react'
import { speicherId } from './api/normalisieren.js'
import { ausFundstelle, ladeFall, leererFall, maxSchrittLaenge, neueId, speichereFall } from './fall.js'

// Ein gemeinsamer „Fall“ für alle Bereiche der Startseite (Suche, Fragen, Mein Fall).
// Ein Context verhindert, dass wir die Funktionen durch jede Komponente einzeln weiterreichen müssen.
const FallKontext = createContext(null)

export function FallProvider({ personId, children }) {
  const [fall, setFall] = useState(() => ladeFall(personId))

  // Bei jeder Änderung speichern (beim ersten Rendern wird nur derselbe Stand erneut geschrieben)
  useEffect(() => {
    speichereFall(personId, fall)
  }, [personId, fall])

  const aktionen = {
    // Nur für die Vorführung („Zurücksetzen“): Mein Fall leeren
    zuruecksetzen() {
      setFall(leererFall())
    },
    merken(fundstelle) {
      const eintrag = ausFundstelle(fundstelle)
      setFall((alt) =>
        alt.gemerkt.some((q) => q.id === eintrag.id) ? alt : { ...alt, gemerkt: [...alt.gemerkt, eintrag] },
      )
    },
    vergessen(id) {
      setFall((alt) => ({ ...alt, gemerkt: alt.gemerkt.filter((q) => q.id !== id) }))
    },
    istGemerkt(fundstelle) {
      const id = speicherId(fundstelle)
      return fall.gemerkt.some((q) => q.id === id)
    },
    schrittHinzufuegen(text) {
      const bereinigt = text.trim().slice(0, maxSchrittLaenge)
      if (!bereinigt) return false
      setFall((alt) => {
        if (alt.schritte.some((s) => s.text.toLowerCase() === bereinigt.toLowerCase())) return alt // keine Dubletten
        return { ...alt, schritte: [...alt.schritte, { id: neueId(), text: bereinigt, erledigt: false }] }
      })
      return true
    },
    // Schritt als erledigt eintragen (legt ihn an, falls er fehlt), z. B. nach dem Speichern der Erinnerung
    schrittErledigt(text) {
      setFall((alt) =>
        alt.schritte.some((s) => s.text === text)
          ? { ...alt, schritte: alt.schritte.map((s) => (s.text === text ? { ...s, erledigt: true } : s)) }
          : { ...alt, schritte: [...alt.schritte, { id: neueId(), text, erledigt: true }] },
      )
    },
    schrittUmschalten(id) {
      setFall((alt) => ({
        ...alt,
        schritte: alt.schritte.map((s) => (s.id === id ? { ...s, erledigt: !s.erledigt } : s)),
      }))
    },
    schrittEntfernen(id) {
      setFall((alt) => ({ ...alt, schritte: alt.schritte.filter((s) => s.id !== id) }))
    },
  }

  return <FallKontext.Provider value={{ fall, ...aktionen }}>{children}</FallKontext.Provider>
}

export function useFall() {
  const wert = useContext(FallKontext)
  if (!wert) throw new Error('useFall nur innerhalb von <FallProvider> verwenden')
  return wert
}
