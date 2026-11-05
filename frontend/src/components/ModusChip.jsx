import { useSyncExternalStore } from 'react'
import { abonniere, holeGrund, holeModus } from '../replay/lotse.js'
import { istPraesentation } from '../praesentation.js'

// Nur im Präsentationsmodus sichtbar: zeigt, ob gerade die Aufzeichnung (Standard) oder Live läuft.
// Taste L wechselt. Fällt Live aus, springt der Chip sichtbar zurück und sagt warum.
export default function ModusChip() {
  const modus = useSyncExternalStore(abonniere, holeModus)
  const grund = useSyncExternalStore(abonniere, holeGrund)
  if (!istPraesentation()) return null
  const live = modus === 'live'
  return (
    <span className="modus-chip" role="status" aria-live="polite">
      <span className={`abzeichen ${live ? 'abzeichen--live' : 'abzeichen--aufgezeichnet'}`} title="Taste L wechselt zwischen Aufgezeichnet und Live">
        {live ? 'Live' : 'Aufgezeichnet'}
      </span>
      {grund && <span className="klein"> {grund}</span>}
    </span>
  )
}

// Kleiner Hinweis „Aufgezeichnet“ für einzelne Blöcke, die aus einer Aufzeichnung stammen
export function AufgezeichnetChip({ hinweis }) {
  return (
    <span className="abzeichen abzeichen--aufgezeichnet" title={hinweis}>
      Aufgezeichnet
    </span>
  )
}
