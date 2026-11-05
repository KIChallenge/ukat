import { ersterSatz } from '../text.js'
import AngabeTag from './AngabeTag.jsx'
import BelegChip from './BelegChip.jsx'

// Wegkarte im Gespräch, zunächst zugeklappt: eine Zeile mit dem Namen und dem Anfang von „Könnte passen, weil …“.
// Aufgeklappt: der erste Satz der Leistungsbeschreibung (wörtlich, Serifenschrift), die Quellen (bei mehreren in EINER
// Zeile „3 Quellen“) und die Stelle, die entscheidet. Sie sagt nie „Sie haben Anspruch“.
export default function WegKarte({ karte, onBeleg }) {
  return (
    <details className="weg">
      <summary className="weg__zusammen">
        <span className="weg__kopf">
          <strong>{karte.titel}</strong> {karte.hauptleistung && <span className="abzeichen">Hauptleistung</span>}{' '}
          {karte.angabe && <AngabeTag />}
        </span>
        {karte.grund && <span className="weg__zeile">Könnte passen: {ersterSatz(karte.grund, 70)}</span>}
      </summary>
      {karte.grund && (
        <p className="weg__grund">
          <span className="weg__weil">Könnte passen, weil</span> <q className="zitat">{karte.grund}</q>
        </p>
      )}
      <QuellenZeile belege={karte.belege} onBeleg={onBeleg} />
      {karte.entscheidet.length > 0 && (
        <p className="hinweis hinweis--eng">Das entscheidet: {karte.entscheidet.join(', ')}. Mehr dazu in der Akte.</p>
      )}
    </details>
  )
}

// Mehrere Quellen stehen in einer Zeile „3 Quellen“, die sich öffnet. Eine einzelne Quelle steht gleich da.
export function QuellenZeile({ belege, onBeleg }) {
  if (!belege || belege.length === 0) return null
  const chips = belege.map((beleg) => <BelegChip key={`${beleg.zitat}|${beleg.text}`} beleg={beleg} onBeleg={onBeleg} />)
  if (belege.length === 1) return <p className="weg__belege">{chips}</p>
  return (
    <details className="quellen">
      <summary>{belege.length} Quellen</summary>
      <p className="weg__belege">{chips}</p>
    </details>
  )
}
