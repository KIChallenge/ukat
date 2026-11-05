import { Brain, LoaderCircle, Send, Trash2, X } from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import { bearbeiteGedaechtnis, ladeGedaechtnis, loescheGedaechtnis } from '../api/gedaechtnis.js'
import { beschreibeFehler } from '../api.js'
import './gedaechtnis.css'

// Gedächtnis des Lotsen für dieses Konto: KI-Zusammenfassung, die gemerkten Angaben, Ändern in eigenen Worten
// (ein KI-Modell setzt die Änderung mit Werkzeugen um) und ein Knopf zum Löschen von allem.
export default function GedaechtnisDialog({ konto, onClose }) {
  const id = useId()
  const dialogRef = useRef(null)
  const [stand, setStand] = useState(null) // { eintraege, zusammenfassung }
  const [phase, setPhase] = useState('laden') // laden | bereit | fehler
  const [fehler, setFehler] = useState('')
  const [anweisung, setAnweisung] = useState('')
  const [arbeitet, setArbeitet] = useState(false)
  const [rueckmeldung, setRueckmeldung] = useState('')
  const [loeschenFragen, setLoeschenFragen] = useState(false)

  useEffect(() => {
    dialogRef.current?.showModal()
    let aktuell = true
    ladeGedaechtnis(konto.id)
      .then((daten) => {
        if (!aktuell) return
        setStand(daten)
        setPhase('bereit')
      })
      .catch((error) => {
        if (!aktuell) return
        setFehler(beschreibeFehler(error, 'ki'))
        setPhase('fehler')
      })
    return () => {
      aktuell = false
    }
  }, [konto.id])

  async function aendern(event) {
    event.preventDefault()
    const text = anweisung.trim()
    if (!text || arbeitet) return
    setArbeitet(true)
    setFehler('')
    setRueckmeldung('')
    try {
      const ergebnis = await bearbeiteGedaechtnis(konto.id, text)
      setStand({ eintraege: ergebnis.eintraege, zusammenfassung: ergebnis.zusammenfassung })
      setRueckmeldung(ergebnis.antwort)
      setAnweisung('')
      setPhase('bereit')
    } catch (error) {
      setFehler(beschreibeFehler(error, 'ki'))
    } finally {
      setArbeitet(false)
    }
  }

  async function loeschen() {
    if (!loeschenFragen) {
      setLoeschenFragen(true)
      return
    }
    setArbeitet(true)
    setFehler('')
    try {
      await loescheGedaechtnis(konto.id)
      setStand({ eintraege: [], zusammenfassung: null })
      setRueckmeldung('Das Gedächtnis wurde gelöscht.')
    } catch (error) {
      setFehler(beschreibeFehler(error, 'ki'))
    } finally {
      setArbeitet(false)
      setLoeschenFragen(false)
    }
  }

  const leer = stand && stand.eintraege.length === 0

  return (
    <dialog
      ref={dialogRef}
      className="gedaechtnis-dialog"
      aria-labelledby={`${id}-titel`}
      onCancel={(event) => {
        event.preventDefault()
        if (!arbeitet) onClose()
      }}
      onClose={onClose}
    >
      <header className="gedaechtnis-kopf">
        <h2 id={`${id}-titel`}>
          <Brain aria-hidden="true" /> Gedächtnis
        </h2>
        <button type="button" className="icon-knopf" aria-label="Schließen" title="Schließen" autoFocus
          disabled={arbeitet} onClick={onClose}>
          <X aria-hidden="true" />
        </button>
      </header>

      <div className="gedaechtnis-inhalt" aria-busy={phase === 'laden' || arbeitet}>
        <p className="gedaechtnis-erklaerung">
          Der Lotse merkt sich wichtige Angaben aus Ihren Gesprächen, etwa Ihr Bundesland oder wer Unterstützung
          braucht, und nutzt sie in allen Chats.
        </p>

        {phase === 'laden' && (
          <p className="gedaechtnis-laden" role="status">
            <LoaderCircle aria-hidden="true" className="dreht" /> Zusammenfassung wird erstellt …
          </p>
        )}
        {phase === 'fehler' && !stand && <p className="gedaechtnis-fehler" role="alert">{fehler}</p>}

        {stand && (
          <>
            <section aria-label="Zusammenfassung" className="gedaechtnis-zusammenfassung">
              {leer ? (
                <p>Noch nichts gemerkt. Erzählen Sie im Chat etwas über sich oder schreiben Sie unten, was sich der
                  Lotse merken soll.</p>
              ) : (
                <p>{stand.zusammenfassung ?? 'Die Zusammenfassung ist gerade nicht verfügbar.'}</p>
              )}
            </section>

            {!leer && (
              <details className="gedaechtnis-eintraege">
                <summary>Alle gemerkten Angaben ({stand.eintraege.length})</summary>
                <ul>
                  {stand.eintraege.map((eintrag) => (
                    <li key={eintrag.id}>{eintrag.text}</li>
                  ))}
                </ul>
              </details>
            )}

            <form className="gedaechtnis-aendern" onSubmit={aendern}>
              <label htmlFor={`${id}-anweisung`}>Gedächtnis ändern</label>
              <div className="gedaechtnis-eingabe">
                <textarea
                  id={`${id}-anweisung`}
                  rows={2}
                  maxLength={1000}
                  value={anweisung}
                  disabled={arbeitet}
                  placeholder="z. B. „Ich bin nach Linz gezogen“ oder „Vergiss die Angabe zu meinem Beruf“"
                  onChange={(event) => setAnweisung(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' && !event.shiftKey) aendern(event)
                  }}
                />
                <button type="submit" className="knopf knopf--haupt" disabled={arbeitet || !anweisung.trim()}>
                  {arbeitet ? <LoaderCircle aria-hidden="true" className="dreht" /> : <Send aria-hidden="true" />}
                  Ändern
                </button>
              </div>
            </form>

            {rueckmeldung && <p className="gedaechtnis-rueckmeldung" role="status">{rueckmeldung}</p>}
            {fehler && <p className="gedaechtnis-fehler" role="alert">{fehler}</p>}
          </>
        )}
      </div>

      {stand && !leer && (
        <footer className="gedaechtnis-fuss">
          <button type="button" className="knopf knopf--gefahr" disabled={arbeitet} onClick={loeschen}>
            <Trash2 aria-hidden="true" />
            {loeschenFragen ? 'Wirklich alles löschen?' : 'Gedächtnis löschen'}
          </button>
        </footer>
      )}
    </dialog>
  )
}
