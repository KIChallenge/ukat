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
    try {
      const ergebnis = await bearbeiteGedaechtnis(konto.id, text)
      setStand({ eintraege: ergebnis.eintraege, zusammenfassung: ergebnis.zusammenfassung })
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
                <p>Noch nichts gemerkt.</p>
              ) : (
                <p>{stand.zusammenfassung ?? 'Die Zusammenfassung ist gerade nicht verfügbar.'}</p>
              )}
            </section>

            <form className="gedaechtnis-aendern" onSubmit={aendern}>
              <div className="gedaechtnis-eingabe">
                <textarea
                  aria-label="Gedächtnis ändern"
                  rows={1}
                  maxLength={1000}
                  value={anweisung}
                  disabled={arbeitet}
                  placeholder="Was soll sich ändern?"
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
