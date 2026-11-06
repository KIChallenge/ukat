import { CalendarCheck, CircleHelp, ClipboardPen, FileText, Route, X } from 'lucide-react'
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ARTEN, STATUS } from '../plan.js'
import SchrittAktionen from './SchrittAktionen.jsx'

const SCHMAL = '(max-width: 767px)'
// Kleine runde Symbole wie die Routenlinie im Prototyp (frontend/start): ein Symbol je Art, der Status steckt in der
// Form des Punkts (leer, aktuell mit Ring, gefüllt = erledigt, gestrichelt = nicht nötig)
const ART_ICON = {
  klaeren: CircleHelp,
  leistung: Route,
  unterlagen: FileText,
  antrag: ClipboardPen,
  erledigen: CalendarCheck,
}

// Der Schrittplan als schmale Spalte zwischen Chatliste und Chat: nur die runden Symbole, sonst nichts. Titel, Status,
// die Zusammenfassung des Lotsen und ggf. eine Datei-Aktion stehen in der Sprechblase rechts daneben (über dem Chat).
// Schritte und Status setzt der Lotse. Ohne Plan bleibt die Spalte leer. Schmal: die Sprechblase ist ein Blatt unten.
export default function PlanLeiste({ plan, children }) {
  const [gewaehlt, setGewaehlt] = useState(null)
  const knoepfe = useRef(new Map())
  const schritt = plan?.steps.find((s) => s.id === gewaehlt) ?? null

  const schliessen = useCallback(
    (zurueck = true) => {
      if (zurueck && gewaehlt) knoepfe.current.get(gewaehlt)?.focus()
      setGewaehlt(null)
    },
    [gewaehlt],
  )

  // Ein Schritt, den der Lotse entfernt hat, hat auch keine Sprechblase mehr
  useEffect(() => {
    if (gewaehlt && !schritt) setGewaehlt(null)
  }, [gewaehlt, schritt])

  return (
    <aside className="plan" aria-label="Ihr Plan">
      {children}
      {plan && (
        <ol className="plan__schritte">
          {plan.steps.map((s) => {
            const Icon = ART_ICON[s.kind]
            return (
              <li key={s.id} className={`route-schritt route-schritt--${s.status}`}>
                <button
                  type="button"
                  ref={(el) => (el ? knoepfe.current.set(s.id, el) : knoepfe.current.delete(s.id))}
                  className="route-schritt__knoten"
                  aria-label={`${s.title} (${ARTEN[s.kind]}, ${STATUS[s.status]})`}
                  title={s.title}
                  aria-expanded={gewaehlt === s.id}
                  aria-haspopup="dialog"
                  onClick={() => (gewaehlt === s.id ? schliessen(false) : setGewaehlt(s.id))}
                >
                  <span className="route-schritt__punkt" aria-hidden="true">
                    <Icon />
                  </span>
                </button>
              </li>
            )
          })}
        </ol>
      )}

      {schritt && (
        <SchrittBlase
          key={schritt.id}
          schritt={schritt}
          anker={knoepfe.current.get(schritt.id)}
          onSchliessen={schliessen}
        />
      )}
    </aside>
  )
}

function SchrittBlase({ schritt, anker, onSchliessen }) {
  const blaseRef = useRef(null)
  const [lage, setLage] = useState(null)
  const titelId = `blase-${schritt.id.replace(/[^a-z0-9_-]/gi, '-')}`

  // Rechts neben dem Schritt (über dem Chat), Pfeil zeigt auf ihn; nie über den Bildschirmrand hinaus
  useLayoutEffect(() => {
    function messen() {
      if (!anker || window.matchMedia?.(SCHMAL).matches) {
        setLage(null)
        return
      }
      const rechteck = anker.getBoundingClientRect()
      const hoehe = blaseRef.current?.offsetHeight ?? 0
      const top = Math.max(12, Math.min(rechteck.top + rechteck.height / 2 - 28, window.innerHeight - hoehe - 12))
      setLage({ top, left: rechteck.right + 14, pfeil: rechteck.top + rechteck.height / 2 - top })
    }
    messen()
    window.addEventListener('resize', messen)
    window.addEventListener('scroll', messen, true)
    return () => {
      window.removeEventListener('resize', messen)
      window.removeEventListener('scroll', messen, true)
    }
  }, [anker, schritt.summary, schritt.status])

  useEffect(() => {
    blaseRef.current?.focus()
  }, [])

  // Esc oder ein Klick daneben schließt (ein Klick auf den eigenen Schritt erledigt der Schritt-Knopf selbst)
  useEffect(() => {
    const beiTaste = (event) => event.key === 'Escape' && onSchliessen()
    const beiKlick = (event) => {
      if (blaseRef.current?.contains(event.target) || anker?.contains(event.target)) return
      onSchliessen(false)
    }
    document.addEventListener('keydown', beiTaste)
    document.addEventListener('mousedown', beiKlick)
    return () => {
      document.removeEventListener('keydown', beiTaste)
      document.removeEventListener('mousedown', beiKlick)
    }
  }, [anker, onSchliessen])

  return (
    <div
      ref={blaseRef}
      className={`schritt-blase${lage ? '' : ' schritt-blase--unten'}`}
      style={lage ? { top: lage.top, left: lage.left, '--pfeil': `${lage.pfeil}px` } : undefined}
      role="dialog"
      aria-labelledby={titelId}
      tabIndex={-1}
    >
      <div className="schritt-blase__kopf">
        <h3 id={titelId} className="schritt-blase__titel">
          {schritt.title}
        </h3>
        <span className={`status-chip status-chip--${schritt.status}`}>{STATUS[schritt.status]}</span>
        <button
          type="button"
          className="icon-knopf icon-knopf--klein"
          aria-label="Schließen"
          onClick={() => onSchliessen()}
        >
          <X aria-hidden="true" />
        </button>
      </div>
      {schritt.summary && (
        <p className="schritt-blase__text" aria-live="polite">
          {schritt.summary}
        </p>
      )}
      {schritt.artifacts.some((d) => d.type === 'document') && (
        <p className="schritt-blase__dateien">
          {schritt.artifacts.filter((d) => d.type === 'document').length} hochgeladene Dokumente in dieser Sitzung
        </p>
      )}
      <SchrittAktionen schritt={schritt} />
    </div>
  )
}
