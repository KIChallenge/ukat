import { CalendarPlus, FileDown } from 'lucide-react'
import { useState } from 'react'
import { beschreibeFehler } from '../api.js'
import { ladeEntwurf } from '../api/sitzung.js'
import { erinnerungIcs, herunterladen, schrittAktionen } from '../plan.js'

const ICONS = { entwurf: FileDown, erinnerung: CalendarPlus }

// Datei-Aktionen eines Schritts in der Sprechblase: PDF-Entwurf herunterladen, Erinnerung als Kalenderdatei.
export default function SchrittAktionen({ schritt }) {
  const [fehler, setFehler] = useState('')
  const [laedt, setLaedt] = useState(null)
  const aktionen = schrittAktionen(schritt)
  if (aktionen.length === 0) return null

  async function ausfuehren(aktion) {
    setFehler('')
    if (aktion.id === 'erinnerung') {
      herunterladen(erinnerungIcs(schritt), 'sv-lotse-erinnerung.ics', 'text/calendar;charset=utf-8')
    } else if (aktion.id === 'entwurf') {
      setLaedt(aktion.id)
      try {
        herunterladen(await ladeEntwurf(aktion.ref), 'antrag-entwurf.pdf', 'application/pdf')
      } catch (error) {
        setFehler(
          error?.status === 404
            ? 'Der Entwurf ist nicht mehr verfügbar (höchstens 24 Stunden).'
            : beschreibeFehler(error),
        )
      } finally {
        setLaedt(null)
      }
    }
  }

  return (
    <div className="schritt-aktionen">
      <div className="schritt-aktionen__liste" role="group" aria-label={`Aktionen zu ${schritt.title}`}>
        {aktionen.map((aktion) => {
          const Icon = ICONS[aktion.id]
          return (
            <button
              key={aktion.id}
              type="button"
              className="schritt-aktion"
              disabled={laedt === aktion.id}
              onClick={() => ausfuehren(aktion)}
            >
              <Icon aria-hidden="true" />
              {laedt === aktion.id ? 'Lädt …' : aktion.label}
            </button>
          )
        })}
      </div>
      {fehler && (
        <p className="schritt-aktionen__fehler" role="alert">
          {fehler}
        </p>
      )}
    </div>
  )
}
