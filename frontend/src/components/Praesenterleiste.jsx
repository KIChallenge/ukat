import { useSyncExternalStore } from 'react'
import { abonniere, holeGrund, holeModus, schalteUm } from '../replay/lotse.js'
import { ROUTE } from '../route.js'

// Nur mit ?praesentation=1 (der Aufrufer zeigt sie sonst gar nicht): kleine Leiste für die Vorführung.
// Betriebsart (Aufgezeichnet / Live), Zurücksetzen und Sprung zu jedem Schritt. Tasten: L, R, 1 bis 6.
export default function Praesenterleiste({ aktuell, onSchritt, onZuruecksetzen }) {
  const modus = useSyncExternalStore(abonniere, holeModus)
  const grund = useSyncExternalStore(abonniere, holeGrund)
  const live = modus === 'live'
  const breit = typeof window !== 'undefined' && window.matchMedia?.('(min-width: 900px)').matches

  return (
    <aside className="praesenter nicht-drucken" aria-label="Vorführung">
      <details open={breit}>
        <summary>
          Vorführung: <strong>{live ? 'Live' : 'Aufgezeichnet'}</strong>
        </summary>
        <div className="praesenter__zeile">
          <button type="button" onClick={schalteUm}>
            {live ? 'Aufgezeichnet (L)' : 'Live (L)'}
          </button>
          <button type="button" onClick={onZuruecksetzen}>
            Zurücksetzen (R)
          </button>
        </div>
        {grund && <p className="klein">{grund}</p>}
        <div className="praesenter__zeile" role="group" aria-label="Zu einem Schritt springen">
          {ROUTE.map((station, index) => (
            <button
              key={station.id}
              type="button"
              className="praesenter__schritt"
              aria-label={`Schritt ${index + 1}: ${station.label}`}
              aria-current={index === aktuell ? 'step' : undefined}
              onClick={() => onSchritt(index)}
            >
              {index + 1}
            </button>
          ))}
        </div>
      </details>
    </aside>
  )
}
