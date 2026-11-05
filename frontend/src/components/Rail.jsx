import { useEffect, useRef } from 'react'
import { formatStand } from '../gespraech/wege.js'
import MehrLesen from './MehrLesen.jsx'

// Die Seitenleiste („Rail“): zeigt zu einem Beleg die Aussage, die Quelle, die Seite oder den Paragrafen und den Stand.
// Rechts am Bildschirmrand (Desktop) oder als Blatt von unten (klein). Esc und „Schließen“ schließen sie; der Fokus
// kehrt zum Beleg-Chip zurück.
export default function Rail({ beleg, onSchliessen }) {
  const schliessenRef = useRef(null)
  const zurueckRef = useRef(null)

  useEffect(() => {
    if (!beleg) return undefined
    zurueckRef.current = document.activeElement
    schliessenRef.current?.focus()
    const beiTaste = (event) => event.key === 'Escape' && onSchliessen()
    window.addEventListener('keydown', beiTaste)
    return () => {
      window.removeEventListener('keydown', beiTaste)
      zurueckRef.current?.focus?.()
    }
  }, [beleg, onSchliessen])

  if (!beleg) return null
  const stand = formatStand(beleg.stand)
  const wörtlich = beleg.art === 'zitat' || beleg.art === 'brief'
  const ausBrief = beleg.art === 'brief'

  return (
    <aside className={`rail nicht-drucken${beleg.links ? ' rail--links' : ''}`} role="dialog" aria-label="Quelle" aria-modal="false">
      <div className="rail__kopf">
        <h2>Quelle</h2>
        <button ref={schliessenRef} type="button" className="knopf--leise" onClick={onSchliessen}>
          Schließen
        </button>
      </div>
      <dl className="rail__liste">
        <dt>{ausBrief ? 'Wörtlich in Ihrem Brief' : wörtlich ? 'Wörtliches Zitat' : 'Aussage im Leistungskatalog'}</dt>
        <dd>
          <q className="zitat zitat--block">{beleg.text}</q>
        </dd>
        <dt>Fundstelle</dt>
        <dd>
          {beleg.zitat}
          {beleg.titel && beleg.titel !== beleg.zitat && <span className="klein"> (Leistung: {beleg.titel})</span>}
        </dd>
        {stand && (
          <>
            <dt>Stand der Beschreibung</dt>
            <dd>{stand}</dd>
          </>
        )}
      </dl>
      {beleg.lesen && (
        <>
          <p className="hinweis hinweis--eng">Den Wortlaut in der Quelle selbst können Sie hier nachlesen:</p>
          <MehrLesen fundstelle={{ titel: beleg.zitat, auszug: '', zitat: beleg.zitat, lesen: beleg.lesen, vollstaendig: false }} />
        </>
      )}
      <p className="hinweis hinweis--eng">
        {ausBrief
          ? 'Das steht so im erfundenen Beispielbrief. Ich übernehme nur, was ausdrücklich im Brief steht. Prüfen müssen Sie es selbst.'
          : 'Die Aussage stammt aus der Leistungsbeschreibung; maßgeblich ist die genannte Quelle. Das ist keine Anspruchsprüfung.'}
      </p>
    </aside>
  )
}
