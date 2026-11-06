import { AlertCircle, ArrowUp, FileText, LoaderCircle, Paperclip, Square, X } from 'lucide-react'
import { useLayoutEffect, useRef, useState } from 'react'
import { QUERY_MAX, QUERY_MIN, SUCHE_MAX_BYTES, utf8Bytes } from '../api.js'
import { ERLAUBT } from '../api/dokumente.js'
import { SPRACHEN } from '../sprache.js'

const MAX_HOEHE = 200 // px; darüber scrollt das Feld
export const STANDARD_FRAGE = 'Was bedeutet dieses Dokument für mich und was sind meine nächsten Schritte?'

// Eingabefeld wie in gängigen Chat-Apps: wächst mit dem Text, Enter sendet, Umschalt+Enter macht eine neue Zeile.
// Während eine Antwort läuft, kann man weiterschreiben, aber nicht senden (keine doppelten Anfragen).
// Bei gestreamten Antworten wird der Senden-Knopf zum Stopp-Knopf (onStopp).
// Die Büroklammer hängt Dokumente an (PDF, JPEG, PNG); sie werden sofort hochgeladen und ausgewertet und gehen
// mit der nächsten Nachricht an den Lotsen. Ohne Text fragt die Nachricht nach den nächsten Schritten.
// Unter dem Feld: Antwortsprache (Automatisch = Sprache der Frage) und Leichte Sprache (sprachwahl, onSprachwahl).
export default function Eingabe({ feldRef, dateiRef: dateiRefVonAussen, laeuft, onSenden, onStopp, anhaenge = [], onDateien,
  onEntfernen, anhangGesperrt, sprachwahl, onSprachwahl }) {
  const [text, setText] = useState('')
  const [fehler, setFehler] = useState('')
  const eigenerDateiRef = useRef(null)
  const dateiRef = dateiRefVonAussen ?? eigenerDateiRef

  useLayoutEffect(() => {
    const feld = feldRef.current
    if (!feld) return
    feld.style.height = 'auto'
    const hoehe = Math.min(feld.scrollHeight, MAX_HOEHE)
    feld.style.height = `${hoehe}px`
    // Scrollleiste nur, wenn der Text wirklich nicht mehr hineinpasst
    feld.style.overflowY = feld.scrollHeight > MAX_HOEHE ? 'auto' : 'hidden'
  }, [text, feldRef])

  const bereit = anhaenge.filter((a) => a.status === 'bereit')
  const laedtNoch = anhaenge.some((a) => a.status === 'laedt')

  function senden() {
    if (laeuft) return
    if (laedtNoch) {
      setFehler('Bitte warten Sie, bis das Dokument ausgewertet ist.')
      return
    }
    const frage = text.trim() || (bereit.length ? STANDARD_FRAGE : '')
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
    onSenden(frage, bereit)
  }

  function beiTaste(event) {
    // isComposing: Bei Eingabehilfen (z. B. Akzente, asiatische Eingabe) bestätigt Enter nur das Zeichen
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      senden()
    }
  }

  const leer = text.trim() === '' && bereit.length === 0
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
        {anhaenge.length > 0 && (
          <ul className="anhaenge" aria-label="Angehängte Dokumente">
            {anhaenge.map((anhang) => (
              <li key={anhang.lokalId} className={`anhang anhang--${anhang.status}`}
                title={anhang.status === 'fehler' ? anhang.fehler : anhang.name}>
                <span className="anhang__symbol" aria-hidden="true">
                  {anhang.status === 'laedt' ? <LoaderCircle className="dreht" />
                    : anhang.status === 'fehler' ? <AlertCircle /> : <FileText />}
                </span>
                <span className="anhang__text">
                  <span className="anhang__name">{anhang.name}</span>
                  <span className="anhang__info">
                    {anhang.status === 'laedt' ? 'Wird ausgewertet …'
                      : anhang.status === 'fehler' ? anhang.fehler
                      : anhang.hinweise ? `${anhang.art} · ${anhang.hinweise} ${anhang.hinweise === 1 ? 'Hinweis' : 'Hinweise'}`
                      : anhang.art}
                  </span>
                </span>
                <button type="button" className="anhang__weg" aria-label={`${anhang.name} entfernen`}
                  title="Entfernen" onClick={() => onEntfernen?.(anhang.lokalId)}>
                  <X aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        )}
        <div className="eingabe__zeile">
          {onDateien && (
            <>
              <button type="button" className="eingabe__anhaengen" aria-label="Dokument anhängen"
                title={anhangGesperrt ? 'Dokumente sind im Live-Modus verfügbar' : 'Dokument anhängen (PDF, JPEG, PNG)'}
                disabled={anhangGesperrt} onClick={() => dateiRef.current?.click()}>
                <Paperclip aria-hidden="true" />
              </button>
              <input ref={dateiRef} type="file" accept={ERLAUBT} multiple hidden tabIndex={-1}
                onChange={(event) => {
                  const dateien = [...(event.target.files ?? [])]
                  event.target.value = ''
                  if (dateien.length) onDateien(dateien)
                }} />
            </>
          )}
          <label htmlFor="frage" className="nur-screenreader">
            Ihre Frage an den SV-Lotsen
          </label>
          <textarea
            id="frage"
            ref={feldRef}
            rows={1}
            value={text}
            maxLength={QUERY_MAX}
            placeholder={bereit.length ? 'Frage zum Dokument (optional) …' : 'Fragen Sie den SV-Lotsen …'}
            onChange={(event) => {
              setText(event.target.value)
              if (fehler) setFehler('')
            }}
            onKeyDown={beiTaste}
            dir="auto"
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
                disabled={leer || laeuft || laedtNoch}
                aria-label={laeuft ? 'Antwort wird erstellt' : 'Frage senden'}
                title={laeuft ? 'Antwort wird erstellt …' : laedtNoch ? 'Dokument wird ausgewertet …' : 'Senden (Enter)'}
              >
                <ArrowUp aria-hidden="true" />
              </button>
            )}
          </div>
        </div>
      </div>
      {sprachwahl && onSprachwahl && (
        <div className="eingabe__sprache">
          <label>
            <span>Antwortsprache</span>
            <select value={sprachwahl.sprache} onChange={(event) => onSprachwahl({ ...sprachwahl, sprache: event.target.value })}
              title="Automatisch: Der Lotse antwortet in der Sprache, in der Sie schreiben. Zitate bleiben deutsche Originale.">
              {SPRACHEN.map(({ code, label }) => (
                <option key={code} value={code} lang={code === 'auto' ? 'de' : code}>{label}</option>
              ))}
            </select>
          </label>
          <button type="button" className="eingabe__leicht" aria-pressed={sprachwahl.leicht}
            title="Kurze Sätze, einfache Wörter, Fachwörter erklärt"
            onClick={() => onSprachwahl({ ...sprachwahl, leicht: !sprachwahl.leicht })}>
            Leichte Sprache
          </button>
        </div>
      )}
    </form>
  )
}
