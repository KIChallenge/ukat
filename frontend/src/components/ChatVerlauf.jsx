import { CircleAlert } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import Antwort from './Antwort.jsx'

// Der Verlauf eines Chats. Neue Nachrichten scrollen nach unten; kommt die Antwort an, bleibt die Ansicht stehen,
// damit man sie von oben lesen kann.
export default function ChatVerlauf({ chat, onWiederholen, onDemoEinschalten }) {
  const endeRef = useRef(null)
  const anzahl = chat.nachrichten.length

  useEffect(() => {
    endeRef.current?.scrollIntoView({ block: 'end' })
  }, [chat.id, anzahl])

  return (
    <div className="verlauf">
      <div className="verlauf__spalte" role="log" aria-label="Unterhaltung">
        {chat.nachrichten.map((nachricht) =>
          nachricht.rolle === 'nutzer' ? (
            <div key={nachricht.id} className="nachricht nachricht--nutzer">
              <p className="blase">{nachricht.text}</p>
            </div>
          ) : (
            <div key={nachricht.id} className="nachricht nachricht--lotse">
              <LotseNachricht
                nachricht={nachricht}
                onWiederholen={(optionen) => onWiederholen(nachricht.id, optionen)}
                onDemoEinschalten={() => onDemoEinschalten(nachricht.id)}
              />
            </div>
          ),
        )}
        <div ref={endeRef} />
      </div>
    </div>
  )
}

function LotseNachricht({ nachricht, onWiederholen, onDemoEinschalten }) {
  if (nachricht.status === 'laedt') {
    return (
      <p className="denkt">
        <span className="denkt__punkte" aria-hidden="true">
          <i />
          <i />
          <i />
        </span>
        Der Lotse durchsucht die Unterlagen …
      </p>
    )
  }
  if (nachricht.status === 'fehler') {
    return <Fehler fehler={nachricht.fehler} onWiederholen={onWiederholen} onDemoEinschalten={onDemoEinschalten} />
  }
  return <Antwort nachricht={nachricht} onWiederholen={onWiederholen} />
}

function Fehler({ fehler, onWiederholen, onDemoEinschalten }) {
  const rest = useRestSekunden(fehler?.wiederAb)

  return (
    <div className="meldung meldung--fehler" role="alert">
      <CircleAlert aria-hidden="true" className="meldung__icon" />
      <div>
        <p>{fehler?.message ?? 'Es ist ein Fehler aufgetreten.'}</p>
        {rest > 0 && <p>Erneut möglich in {rest} s.</p>}
        <div className="meldung__knoepfe">
          {fehler?.wiederholbar !== false && (
            <button type="button" className="knopf knopf--rahmen" disabled={rest > 0} onClick={() => onWiederholen()}>
              Erneut versuchen
            </button>
          )}
          {fehler?.nichtVerfuegbar && (
            <button type="button" className="knopf knopf--rahmen" onClick={onDemoEinschalten}>
              Aufgezeichnete Antwort zeigen
            </button>
          )}
        </div>
      </div>
    </div>
  )
}

// Sekunden bis zum Zeitpunkt `bis` (ms), tickt jede Sekunde, solange noch Zeit übrig ist.
function useRestSekunden(bis) {
  const rechne = () => (bis ? Math.max(0, Math.ceil((bis - Date.now()) / 1000)) : 0)
  const [rest, setRest] = useState(rechne)

  useEffect(() => {
    setRest(rechne())
    if (!bis) return undefined
    const timer = setInterval(() => {
      const neu = rechne()
      setRest(neu)
      if (neu <= 0) clearInterval(timer)
    }, 1000)
    return () => clearInterval(timer)
    // rechne hängt nur von bis ab
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bis])

  return rest
}
