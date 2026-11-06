import { useEffect, useState } from 'react'
import './begleiter.css'
import { normalisiereCode, wegAusAdresse } from './kanal.js'

// Prüfstand für Entwicklerinnen und Entwickler: links die echte App als Gastgeber, rechts die Seite der
// mitschauenden Person. Sobald links ein Code erscheint, öffnet sich rechts automatisch die Zuschauer-Seite.
export default function Pruefstand() {
  const [code, setCode] = useState(null)
  const [schluessel, setSchluessel] = useState(null)

  useEffect(() => {
    const beiNachricht = (event) => {
      if (event.origin !== window.location.origin) return
      const daten = event.data
      if (daten && daten.begleiter === 'code') {
        setCode(normalisiereCode(daten.code))
        setSchluessel(typeof daten.schluessel === 'string' ? daten.schluessel : null)
      }
    }
    window.addEventListener('message', beiNachricht)
    return () => window.removeEventListener('message', beiNachricht)
  }, [])

  const zusatz = wegAusAdresse() === 'geraet' ? '&weg=geraet' : ''
  const zuschauerAdresse = code ? `/?mitschauen=${code}${zusatz}${schluessel ? `#k=${schluessel}` : ''}` : null

  return (
    <div className="pruefstand">
      <section className="pruefstand__spalte" aria-label="Gastgeber">
        <h2>Links: Gastgeber (die Nutzerin). Melden Sie sich an und klicken Sie oben auf „Mitschauen“.</h2>
        <iframe title="Gastgeber" src={zusatz ? '/?weg=geraet' : '/'} />
      </section>
      <section className="pruefstand__spalte" aria-label="Zuschauer">
        <h2>
          Rechts: Zuschauer (die Begleitperson).{' '}
          {zuschauerAdresse && (
            <a href={zuschauerAdresse} target="_blank" rel="noreferrer">
              In neuem Fenster öffnen
            </a>
          )}
        </h2>
        {zuschauerAdresse ? (
          <iframe key={code} title="Zuschauer" src={zuschauerAdresse} />
        ) : (
          <p className="pruefstand__leer">Warten auf den Code von links …</p>
        )}
      </section>
    </div>
  )
}
