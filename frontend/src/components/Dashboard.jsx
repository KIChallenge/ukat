import { useEffect, useState } from 'react'
import { FallProvider, useFall } from '../FallKontext.jsx'
import { istPraesentation } from '../praesentation.js'
import { schalteUm } from '../replay/lotse.js'
import { ROUTE, streifenText } from '../route.js'
import { leseSpeicher, schreibeSpeicher } from '../storage.js'
import AkteAusSatz from './AkteAusSatz.jsx'
import AskPanel from './AskPanel.jsx'
import BackendStatus from './BackendStatus.jsx'
import BriefZuAntrag from './BriefZuAntrag.jsx'
import FallPanel from './FallPanel.jsx'
import Icon from './Icon.jsx'
import Routenlinie from './Routenlinie.jsx'
import SearchPanel from './SearchPanel.jsx'

// Startseite: links das Gespräch (42 %), rechts die Akte (58 %) mit der Routenlinie. Auf kleinen Bildschirmen nur das
// Gespräch und ein fester Streifen („3/6 Brief“), der die Akte als Vollbild öffnet. Der FallProvider stellt „Mein Fall“
// allen Bereichen zur Verfügung. Alle Ansichten bleiben im Speicher (nur ausgeblendet), damit nichts verloren geht.
export default function Dashboard({ person }) {
  return (
    <FallProvider personId={person.id}>
      <Rahmen person={person} />
    </FallProvider>
  )
}

function Rahmen({ person }) {
  const praesentation = istPraesentation()
  const { fall } = useFall()
  const [schritt, setSchritt] = useState(0)
  const [ansicht, setAnsicht] = useState('akte') // 'akte' | 'brief' | 'fall' | 'suche'
  const [aktenOffen, setAktenOffen] = useState(false) // nur auf kleinen Bildschirmen relevant
  const [demo, setDemo] = useState(() => leseSpeicher('sv.demo') === '1')
  const [suchStart, setSuchStart] = useState(null)
  const eintraege = fall.gemerkt.length + fall.schritte.length

  // Esc schließt die Akte im Vollbild
  useEffect(() => {
    if (!aktenOffen) return undefined
    const beiTaste = (event) => event.key === 'Escape' && setAktenOffen(false)
    window.addEventListener('keydown', beiTaste)
    return () => window.removeEventListener('keydown', beiTaste)
  }, [aktenOffen])

  // Präsentationstaste L: zwischen Aufgezeichnet (Standard) und Live wechseln, nicht beim Tippen in Feldern
  useEffect(() => {
    if (!praesentation) return undefined
    const beiTaste = (event) => {
      if (event.metaKey || event.ctrlKey || event.altKey) return
      const ziel = event.target
      if (ziel instanceof HTMLElement && (ziel.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(ziel.tagName))) return
      if (event.key === 'l' || event.key === 'L') schalteUm()
    }
    window.addEventListener('keydown', beiTaste)
    return () => window.removeEventListener('keydown', beiTaste)
  }, [praesentation])

  function demoAendern(an) {
    schreibeSpeicher('sv.demo', an ? '1' : '0')
    setDemo(an)
  }

  function inQuellenSuchen(text) {
    setSuchStart({ text, nummer: Date.now() })
    setAnsicht('suche')
    setAktenOffen(true)
  }

  function stationWaehlen(index) {
    const station = ROUTE[index]
    setSchritt(index)
    if (station.ansicht) setAnsicht(station.ansicht)
    if (station.fokus) {
      // Station wirkt im Gespräch: Akte schließen und das Feld ansteuern
      setAktenOffen(false)
      setTimeout(() => document.getElementById(station.fokus)?.focus(), 0)
    }
  }

  return (
    <div className="rahmen">
      <section className="pane pane--gespraech" aria-label="Gespräch">
        <h1 className="nicht-drucken">Ihr Überblick</h1>
        <p className="lead nicht-drucken">{person.begruessung}</p>
        {person.situation && (
          <p className="situation nicht-drucken">
            <strong>Beispielsituation:</strong> {person.situation}
          </p>
        )}
        <AskPanel
          beispiele={person.fragen}
          demo={demo}
          zeigeDemoSchalter={praesentation}
          onDemoChange={demoAendern}
          onQuellenSuche={inQuellenSuchen}
        />
        {praesentation && <BackendStatus />}
      </section>

      <aside id="akte" className={`pane pane--akte${aktenOffen ? ' pane--akte-offen' : ''}`} aria-label="Akte">
        <div className="akte-kopf nicht-drucken">
          <button type="button" className="knopf--leise" onClick={() => setAktenOffen(false)}>
            Zurück zum Gespräch
          </button>
        </div>
        <div className="akte-innen">
          <Routenlinie
            schritt={schritt}
            praesentation={praesentation}
            zaehler={{ erledigen: eintraege }}
            onWahl={stationWaehlen}
          />
          <div className="akte-inhalt">
            <div className="ansicht" hidden={ansicht !== 'akte'}>
              <AkteAusSatz />
            </div>
            {praesentation && (
              <div className="ansicht" hidden={ansicht !== 'brief'}>
                <BriefZuAntrag />
              </div>
            )}
            <div className="ansicht" hidden={ansicht !== 'fall'}>
              <FallPanel person={person} />
            </div>
            <div className="ansicht" hidden={ansicht !== 'suche'}>
              <SearchPanel beispiele={person.beispiele} startAnfrage={suchStart} aktiv={ansicht === 'suche'} />
            </div>
            <p className="akte-fuss nicht-drucken">
              {ansicht === 'suche' ? (
                <button type="button" className="verweis-knopf" onClick={() => setAnsicht(ROUTE[schritt].ansicht ?? 'akte')}>
                  Zurück zur Akte
                </button>
              ) : (
                <button type="button" className="verweis-knopf" onClick={() => setAnsicht('suche')}>
                  Quellen selbst durchsuchen
                </button>
              )}
            </p>
          </div>
        </div>
      </aside>

      {/* Nur auf kleinen Bildschirmen: fester Streifen, 44 px hoch, öffnet die Akte als Vollbild */}
      <button
        type="button"
        className="streifen nicht-drucken"
        aria-expanded={aktenOffen}
        aria-controls="akte"
        onClick={() => setAktenOffen(true)}
      >
        <Icon name={ROUTE[schritt].icon} size={18} />
        <span className="streifen__text">{streifenText(schritt)}</span>
        <span className="streifen__hinweis">Akte öffnen</span>
      </button>
    </div>
  )
}
