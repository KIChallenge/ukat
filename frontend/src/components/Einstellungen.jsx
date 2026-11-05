import { useEffect, useRef, useState } from 'react'
import { SPRACHEN } from '../api.js'

export const SCHRIFTSTUFEN = [
  { wert: 0, label: 'Normal' },
  { wert: 1, label: 'Größer' },
  { wert: 2, label: 'Am größten' },
]

// Das eine Einstellungsfenster. Hier liegt alles, was nicht zum Gespräch gehört: Schriftgröße, Sprache der Erklärung,
// Einfache Sprache und „Gespräch löschen“. Esc und „Fertig“ schließen; der Fokus kehrt zum Knopf zurück.
export default function Einstellungen({ offen, onSchliessen, schrift, onSchrift, g }) {
  const [loeschen, setLoeschen] = useState(false)
  const fertigRef = useRef(null)
  const zurueckRef = useRef(null)

  useEffect(() => {
    if (!offen) return undefined
    zurueckRef.current = document.activeElement
    setLoeschen(false)
    fertigRef.current?.focus()
    const beiTaste = (event) => event.key === 'Escape' && onSchliessen()
    window.addEventListener('keydown', beiTaste)
    return () => {
      window.removeEventListener('keydown', beiTaste)
      zurueckRef.current?.focus?.()
    }
  }, [offen, onSchliessen])

  if (!offen) return null
  const hatInhalt = g.nachrichten.length > 0 || g.akte || g.brief

  return (
    <div className="einst-grund nicht-drucken" onClick={(event) => event.target === event.currentTarget && onSchliessen()}>
      <section className="einst" role="dialog" aria-modal="true" aria-labelledby="einst-titel">
        <h2 id="einst-titel">Einstellungen</h2>

        <fieldset className="einst__gruppe">
          <legend>Schrift größer</legend>
          <div className="stufen">
            {SCHRIFTSTUFEN.map((stufe) => (
              <label key={stufe.wert} className={`stufe${schrift === stufe.wert ? ' stufe--an' : ''}`}>
                <input type="radio" name="schrift" checked={schrift === stufe.wert} onChange={() => onSchrift(stufe.wert)} />
                {stufe.label}
              </label>
            ))}
          </div>
        </fieldset>

        <div className="einst__gruppe">
          <label htmlFor="sprache" className="einst__beschriftung">
            Sprache der Erklärung
          </label>
          <select id="sprache" value={g.sprache} onChange={(event) => g.setSprache(event.target.value)}>
            {SPRACHEN.map((s) => (
              <option key={s.code} value={s.code} lang={s.code}>
                {s.code === 'de' ? 'Deutsch (keine zusätzliche Erklärung)' : s.name}
              </option>
            ))}
          </select>
        </div>

        <div className="einst__gruppe">
          <label className="einst__haken">
            <input type="checkbox" checked={g.leicht} onChange={(event) => g.setLeicht(event.target.checked)} />
            <span>Einfache Sprache</span>
          </label>
        </div>

        <div className="einst__gruppe">
          {!loeschen ? (
            <button type="button" disabled={!hatInhalt} onClick={() => setLoeschen(true)}>
              Gespräch löschen
            </button>
          ) : (
            <div role="alert">
              <p>Das Gespräch, die Akte und der Antragsentwurf werden von diesem Gerät gelöscht.</p>
              <div className="einst__zeile">
                <button
                  type="button"
                  className="knopf--gefahr"
                  onClick={() => {
                    g.loesche()
                    onSchliessen()
                  }}
                >
                  Ja, löschen
                </button>
                <button type="button" onClick={() => setLoeschen(false)}>
                  Abbrechen
                </button>
              </div>
            </div>
          )}
        </div>

        <button ref={fertigRef} type="button" className="knopf--haupt" onClick={onSchliessen}>
          Fertig
        </button>
      </section>
    </div>
  )
}
