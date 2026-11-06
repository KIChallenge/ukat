import { CircleAlert, FileText } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import Antwort, { DOKUMENT_VERGLEICH, KiErklaerungLabel } from './Antwort.jsx'
import Markdown from './Markdown.jsx'

// Eigene Texte je Phase des Streams (die Servertexte richten sich teils an Entwickler)
const PHASEN = {
  dokumente: 'Lese Ihre Dokumente …',
  verstehen: 'Verstehe Ihr Anliegen …',
  suche: 'Suche passende Quellen …',
  belege: 'Prüfe die Zitate …',
  erklaerung: 'Formuliere die Antwort …',
  dokument_erklaerung: 'Lese Ihr Dokument …',
  plan: 'Aktualisiere Ihren Plan …',
}

// Der Verlauf eines Chats. Neue Nachrichten scrollen nach unten. Während eine Antwort hereinströmt, folgt die Ansicht
// nur, solange man unten ist; wer hochscrollt, um zu lesen, wird nicht zurückgerissen.
export default function ChatVerlauf({ chat, lauf, laeuft, onFrage, onFormularVorbereiten, onWiederholen, onDemoEinschalten }) {
  const bereichRef = useRef(null)
  const endeRef = useRef(null)
  const untenRef = useRef(true)
  const anzahl = chat.nachrichten.length
  // Schnellantworten (Rückfrage-Optionen, Folgefragen) gibt es nur an der letzten Nachricht
  const letzteId = chat.nachrichten.at(-1)?.id

  useEffect(() => {
    untenRef.current = true
    endeRef.current?.scrollIntoView({ block: 'end' })
  }, [chat.id, anzahl])

  useEffect(() => {
    if (lauf && untenRef.current) endeRef.current?.scrollIntoView({ block: 'end' })
  }, [lauf])

  function beimScrollen() {
    const bereich = bereichRef.current
    if (bereich) untenRef.current = bereich.scrollHeight - bereich.scrollTop - bereich.clientHeight < 80
  }

  return (
    <div className="verlauf" ref={bereichRef} onScroll={beimScrollen}>
      <div className="verlauf__spalte" role="log" aria-label="Unterhaltung">
        {chat.nachrichten.map((nachricht) =>
          nachricht.rolle === 'nutzer' ? (
            <div key={nachricht.id} dir="auto" className="nachricht nachricht--nutzer">
              {nachricht.anhaenge?.length > 0 && (
                <ul className="anhaenge" aria-label="Angehängte Dokumente">
                  {nachricht.anhaenge.map((anhang) => (
                    <li key={anhang.id} className="anhang anhang--bereit" title={anhang.name}>
                      <span className="anhang__symbol" aria-hidden="true"><FileText /></span>
                      <span className="anhang__text">
                        <span className="anhang__name">{anhang.name}</span>
                        <span className="anhang__info">{anhang.art}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              <p className="blase">{nachricht.text}</p>
            </div>
          ) : (
            <div key={nachricht.id} className="nachricht nachricht--lotse">
              <LotseNachricht
                nachricht={nachricht}
                lauf={lauf?.nachrichtId === nachricht.id ? lauf : null}
                gesperrt={laeuft}
                onSchnellantwort={nachricht.id === letzteId ? onFrage : undefined}
                onFormularVorbereiten={onFormularVorbereiten}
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

function LotseNachricht({ nachricht, lauf, gesperrt, onSchnellantwort, onFormularVorbereiten, onWiederholen, onDemoEinschalten }) {
  if (nachricht.status === 'laedt') {
    return lauf ? <Zwischenstand lauf={lauf} /> : <Denkt text="Der Lotse durchsucht die Unterlagen …" />
  }
  if (nachricht.status === 'fehler') {
    return (
      <Fehler
        fehler={nachricht.fehler}
        gesperrt={gesperrt}
        onWiederholen={onWiederholen}
        onDemoEinschalten={onDemoEinschalten}
      />
    )
  }
  return (
    <Antwort nachricht={nachricht} gesperrt={gesperrt} onSchnellantwort={onSchnellantwort}
      onFormularVorbereiten={onFormularVorbereiten} onWiederholen={onWiederholen} />
  )
}

function Denkt({ text }) {
  return (
    <p className="denkt">
      <span className="denkt__punkte" aria-hidden="true">
        <i />
        <i />
        <i />
      </span>
      {text}
    </p>
  )
}

// Die wachsende Erklärung; Quellen dienen hier nur zum Zuordnen der Quellenverweise.
// Vorläufig: Das Ergebnis (result) ersetzt diesen Stand; bei Abbruch verschwindet er ganz.
function Zwischenstand({ lauf }) {
  const zwischen = lauf.zwischen
  const quellenIds = zwischen?.quellen.map((quelle) => quelle.id) ?? []

  return (
    <article dir="auto" className="antwort antwort--laeuft" aria-busy="true" aria-label="Antwort wird erstellt">
      {lauf.erklaerung ? (
        <>
          <KiErklaerungLabel vergleich={lauf.phase === 'dokument_erklaerung' ? DOKUMENT_VERGLEICH : undefined} />
          <Markdown text={lauf.erklaerung} quellenIds={quellenIds} streamt />
        </>
      ) : (
        <Denkt text={PHASEN[lauf.phase] ?? PHASEN.suche} />
      )}
    </article>
  )
}

function Fehler({ fehler, gesperrt, onWiederholen, onDemoEinschalten }) {
  const rest = useRestSekunden(fehler?.wiederAb)

  return (
    <div className={`meldung ${fehler?.gestoppt ? 'meldung--neutral' : 'meldung--fehler'}`} role="alert">
      {!fehler?.gestoppt && <CircleAlert aria-hidden="true" className="meldung__icon" />}
      <div>
        <p>{fehler?.message ?? 'Es ist ein Fehler aufgetreten.'}</p>
        {rest > 0 && <p>Erneut möglich in {rest} s.</p>}
        <div className="meldung__knoepfe">
          {fehler?.wiederholbar !== false && (
            <button
              type="button"
              className="knopf knopf--rahmen"
              disabled={rest > 0 || gesperrt}
              onClick={() => onWiederholen()}
            >
              Erneut versuchen
            </button>
          )}
          {fehler?.nichtVerfuegbar && (
            <button type="button" className="knopf knopf--rahmen" disabled={gesperrt} onClick={onDemoEinschalten}>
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
