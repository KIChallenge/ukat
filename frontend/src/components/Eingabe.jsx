import { ArrowUp, Square } from 'lucide-react'
import { useLayoutEffect, useState } from 'react'
import { QUERY_MAX, QUERY_MIN, SUCHE_MAX_BYTES, utf8Bytes } from '../api.js'

const MAX_HOEHE = 200 // px; darüber scrollt das Feld

// Eingabefeld wie in gängigen Chat-Apps: wächst mit dem Text, Enter sendet, Umschalt+Enter macht eine neue Zeile.
// Während eine Antwort läuft, kann man weiterschreiben, aber nicht senden (keine doppelten Anfragen).
// Bei gestreamten Antworten wird der Senden-Knopf zum Stopp-Knopf (onStopp).
export default function Eingabe({ feldRef, laeuft, onSenden, onStopp }) {
  const [text, setText] = useState('')
  const [fehler, setFehler] = useState('')

  useLayoutEffect(() => {
    const feld = feldRef.current
    if (!feld) return
    feld.style.height = 'auto'
    feld.style.height = `${Math.min(feld.scrollHeight, MAX_HOEHE)}px`
  }, [text, feldRef])

  function senden() {
    if (laeuft) return
    const frage = text.trim()
    if (frage === '') return
    if (frage.length < QUERY_MIN || frage.length > QUERY_MAX) {
      setFehler(`Bitte ${QUERY_MIN} bis ${QUERY_MAX} Zeichen eingeben.`)
      return
    }
    // Das Backend sucht mit dem Fragetext; die Suche erlaubt höchstens 512 Bytes (Umlaute zählen doppelt).
    if (utf8Bytes(frage) > SUCHE_MAX_BYTES) {
      setFehler('Die Frage ist zu lang. Bitte kürzen Sie sie.')
      return
    }
    setFehler('')
    setText('')
    onSenden(frage)
  }

  function beiTaste(event) {
    // isComposing: Bei Eingabehilfen (z. B. Akzente, asiatische Eingabe) bestätigt Enter nur das Zeichen
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      senden()
    }
  }

  const leer = text.trim() === ''
  const zeigeZaehler = text.length > QUERY_MAX - 100

  return (
    <form
      className="eingabe"
      onSubmit={(event) => {
        event.preventDefault()
        senden()
      }}
    >
      {fehler && (
        <p id="frage-fehler" className="eingabe__fehler" role="alert">
          {fehler}
        </p>
      )}
      <div className="eingabe__feld">
        <label htmlFor="frage" className="nur-screenreader">
          Ihre Frage an den SV-Lotsen
        </label>
        <textarea
          id="frage"
          ref={feldRef}
          rows={1}
          value={text}
          maxLength={QUERY_MAX}
          placeholder="Fragen Sie den SV-Lotsen …"
          onChange={(event) => {
            setText(event.target.value)
            if (fehler) setFehler('')
          }}
          onKeyDown={beiTaste}
          aria-invalid={fehler ? 'true' : 'false'}
          aria-describedby={fehler ? 'frage-fehler' : undefined}
        />
        <div className="eingabe__leiste">
          {zeigeZaehler && (
            <span className="eingabe__zaehler" aria-live="polite">
              {text.length}/{QUERY_MAX}
            </span>
          )}
          {laeuft && onStopp ? (
            <button type="button" className="senden senden--stopp" aria-label="Antwort stoppen" title="Stoppen" onClick={onStopp}>
              <Square aria-hidden="true" />
            </button>
          ) : (
            <button
              type="submit"
              className="senden"
              disabled={leer || laeuft}
              aria-label={laeuft ? 'Antwort wird erstellt' : 'Frage senden'}
              title={laeuft ? 'Antwort wird erstellt …' : 'Senden (Enter)'}
            >
              <ArrowUp aria-hidden="true" />
            </button>
          )}
        </div>
      </div>
    </form>
  )
}
