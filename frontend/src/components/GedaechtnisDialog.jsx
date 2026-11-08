import { Brain, LoaderCircle, RotateCcw, Send, Trash2, X } from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import { bearbeiteGedaechtnis, ladeGedaechtnis, loescheGedaechtnis, vergissEintrag } from '../api/gedaechtnis.js'
import { beschreibeFehler } from '../api.js'
import './gedaechtnis.css'

// Gedächtnis des Lotsen für dieses Konto: KI-Zusammenfassung, die gemerkten Angaben, Ändern in eigenen Worten
// (ein KI-Modell setzt die Änderung mit Werkzeugen um), ein Kreuz je Eintrag und ein Knopf zum Löschen von allem.
// Ist das Gedächtnis nicht erreichbar, steht das sichtbar da (mit „Erneut versuchen“) statt einer leeren Liste.
export default function GedaechtnisDialog({ konto, onClose }) {
  const id = useId()
  const dialogRef = useRef(null)
  const [stand, setStand] = useState(null) // { eintraege, zusammenfassung }
  const [phase, setPhase] = useState('laden') // laden | bereit | fehler
  const [fehler, setFehler] = useState('')
  const [anweisung, setAnweisung] = useState('')
  const [arbeitet, setArbeitet] = useState(false)
  const [loeschenFragen, setLoeschenFragen] = useState(false)
  const [versuch, setVersuch] = useState(0)

  useEffect(() => {
    if (!dialogRef.current?.open) dialogRef.current?.showModal()
    let aktuell = true
    setPhase('laden')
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
  }, [konto.id, versuch])

  async function vergessen(eintrag) {
    if (arbeitet) return
    setArbeitet(true)
    setFehler('')
    try {
      const daten = await vergissEintrag(konto.id, eintrag.id)
      setStand(daten)
    } catch (error) {
      setFehler(beschreibeFehler(error, 'ki'))
    } finally {
      setArbeitet(false)
    }
  }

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
        {phase === 'fehler' && !stand && (
          <div className="gedaechtnis-fehler" role="alert">
            <p>
              <strong>Das Gedächtnis ist gerade nicht erreichbar.</strong> Ihre gespeicherten Angaben sind dadurch nicht
              gelöscht. {fehler}
            </p>
            <button type="button" className="knopf" onClick={() => setVersuch((n) => n + 1)}>
              <RotateCcw aria-hidden="true" /> Erneut versuchen
            </button>
          </div>
        )}

        {stand && (
          <>
            <section aria-label="Zusammenfassung" className="gedaechtnis-zusammenfassung">
              {leer ? (
                <p>Noch nichts gemerkt.</p>
              ) : (
                <p>{stand.zusammenfassung ?? 'Die Zusammenfassung ist gerade nicht verfügbar. Ihre Angaben stehen unten.'}</p>
              )}
            </section>

            {!leer && (
              <section aria-label="Gemerkte Angaben">
                <h3 className="gedaechtnis-liste-titel">Gemerkte Angaben</h3>
                <ul className="gedaechtnis-liste">
                  {stand.eintraege.map((eintrag) => (
                    <li key={eintrag.id}>
                      <span>{eintrag.text}</span>
                      <button type="button" className="icon-knopf" disabled={arbeitet}
                        aria-label={`„${eintrag.text}“ vergessen`} title="Diese Angabe vergessen"
                        onClick={() => vergessen(eintrag)}>
                        <X aria-hidden="true" />
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            )}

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
