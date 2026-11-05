import { useCallback, useEffect, useRef, useState } from 'react'
import { FallProvider, useFall } from '../FallKontext.jsx'
import { useGespraech } from '../gespraech/useGespraech.js'
import { istPraesentation } from '../praesentation.js'
import { naechsteFrage as naechsteBriefFrage } from '../brief/antrag.js'
import { ERINNERUNG_SCHRITT } from '../erinnerung.js'
import { schalteUm } from '../replay/lotse.js'
import { routeZustand } from '../gespraech/skript.js'
import { ROUTE, streifenText } from '../route.js'
import AkteAnsicht from './AkteAnsicht.jsx'
import BackendStatus from './BackendStatus.jsx'
import BriefAnsicht, { briefFelder } from './BriefAnsicht.jsx'
import Einstellungen from './Einstellungen.jsx'
import FallPanel from './FallPanel.jsx'
import Gespraech from './Gespraech.jsx'
import Header from './Header.jsx'
import Icon from './Icon.jsx'
import Praesenterleiste from './Praesenterleiste.jsx'
import Rail from './Rail.jsx'
import Routenlinie from './Routenlinie.jsx'
import SearchPanel from './SearchPanel.jsx'

// Startseite: links das Gespräch (42 %), rechts die Akte (58 %) mit der Routenlinie. Auf kleinen Bildschirmen nur das
// Gespräch und ein fester Streifen („3/6 Brief“), der die Akte als Vollbild öffnet. Der FallProvider stellt „Mein Fall“
// allen Bereichen zur Verfügung. Alle Ansichten bleiben im Speicher (nur ausgeblendet), damit nichts verloren geht.
export default function Dashboard({ person, schrift, onSchrift }) {
  return (
    <FallProvider personId={person.id}>
      <Rahmen person={person} schrift={schrift} onSchrift={onSchrift} />
    </FallProvider>
  )
}

function Rahmen({ person, schrift, onSchrift }) {
  const praesentation = istPraesentation()
  const { fall, zuruecksetzen } = useFall()
  const g = useGespraech()
  const [ansicht, setAnsicht] = useState('akte') // 'akte' | 'brief' | 'fall' | 'suche'
  const [aktenOffen, setAktenOffen] = useState(false) // nur auf kleinen Bildschirmen relevant
  const [suchStart, setSuchStart] = useState(null)
  const [beleg, setBeleg] = useState(null) // Quelle in der Seitenleiste
  const [einstellungen, setEinstellungen] = useState(false)
  const einstellungenSchliessen = useCallback(() => setEinstellungen(false), [])
  const belegSchliessen = useCallback(() => setBeleg(null), [])
  const eintraege = fall.gemerkt.length + fall.schritte.length
  // Fortschritt kommt aus dem Stand der Akte, nicht aus Klicks: Die Routenlinie füllt sich mit dem Gespräch
  const briefAntragFelder = g.brief ? briefFelder(g.brief) : null
  const route = routeZustand(g.akte, {
    briefErledigt: !!g.brief,
    antragErledigt: !!g.brief && naechsteBriefFrage(briefAntragFelder, g.brief.antworten) === null,
    erinnerungErledigt: fall.schritte.some((s) => s.text === ERINNERUNG_SCHRITT && s.erledigt),
  })
  // Die Akte erscheint erst, wenn sie etwas enthält: vorher steht das Gespräch allein in der Mitte
  const mitAkte = !!(g.akte || g.brief)

  // Wenn ein Brief angehängt wird, zeigt die Akte ihn sofort
  const briefDa = !!g.brief
  useEffect(() => {
    if (briefDa) setAnsicht('brief')
  }, [briefDa])

  // Esc schließt die Akte im Vollbild
  useEffect(() => {
    if (!aktenOffen) return undefined
    const beiTaste = (event) => event.key === 'Escape' && setAktenOffen(false)
    window.addEventListener('keydown', beiTaste)
    return () => window.removeEventListener('keydown', beiTaste)
  }, [aktenOffen])

  // Vorführung (nur mit ?praesentation=1): L = Live/Aufgezeichnet, R = zurücksetzen, 1 bis 6 = Schritt. Nicht beim Tippen.
  // Die Funktionen ändern sich bei jedem Zeichnen; der Verweis hält die Tastenbelegung immer aktuell.
  const vorfuehrung = useRef({})
  vorfuehrung.current = { reset: zuruecksetzenAlles, schritt: stationWaehlen }
  useEffect(() => {
    if (!praesentation) return undefined
    const beiTaste = (event) => {
      if (event.metaKey || event.ctrlKey || event.altKey) return
      const ziel = event.target
      if (ziel instanceof HTMLElement && (ziel.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(ziel.tagName))) return
      if (event.key === 'l' || event.key === 'L') schalteUm()
      else if (event.key === 'r' || event.key === 'R') vorfuehrung.current.reset()
      else if (/^[1-6]$/.test(event.key)) vorfuehrung.current.schritt(Number(event.key) - 1)
    }
    window.addEventListener('keydown', beiTaste)
    return () => window.removeEventListener('keydown', beiTaste)
  }, [praesentation])

  function inQuellenSuchen(text) {
    setSuchStart({ text, nummer: Date.now() })
    setAnsicht('suche')
    setAktenOffen(true)
  }

  // Gespräch, Akte, Brief und „Mein Fall“ leeren (Vorführung). Die Betriebsart bleibt.
  function zuruecksetzenAlles() {
    g.loesche()
    zuruecksetzen()
    setBeleg(null)
    setAnsicht('akte')
    setAktenOffen(false)
  }

  function stationWaehlen(index) {
    const station = ROUTE[index]
    if (station.ansicht) {
      setAnsicht(station.ansicht)
      // Klein: die Akte erscheint als Vollbild
      if (window.matchMedia?.('(max-width: 899px)').matches) setAktenOffen(true)
    }
    if (station.fokus) {
      // Station wirkt im Gespräch: Akte schließen und das Feld ansteuern
      setAktenOffen(false)
      setTimeout(() => document.getElementById(station.fokus)?.focus(), 0)
    }
  }

  return (
    <div className={`app${mitAkte ? ' app--streifen' : ''}`}>
      <a className="skip" href="#inhalt">
        Zum Inhalt springen
      </a>
      <Header onEinstellungen={() => setEinstellungen(true)} />
      <main id="inhalt" className="seite">
      <div className={`rahmen${mitAkte ? ' rahmen--akte' : ''}`}>
        <Gespraech
          g={g}
          person={person}
          onQuellenSuche={inQuellenSuchen}
          onBeleg={setBeleg}
          onAkteOeffnen={() => {
            setAnsicht('brief')
            setAktenOffen(true)
          }}
        />

        <aside id="akte" className={`pane pane--akte${aktenOffen ? ' pane--akte-offen' : ''}`} aria-label="Akte">
          <div className="akte-kopf nicht-drucken">
            <button type="button" className="knopf--leise" onClick={() => setAktenOffen(false)}>
              Zurück zum Gespräch
            </button>
          </div>
          <div className="akte-innen">
            <Routenlinie
              erledigt={route.erledigt}
              aktuell={route.aktuell}
              zaehler={{ erledigen: eintraege }}
              onWahl={stationWaehlen}
            />
            <div className="akte-inhalt">
              <div className="ansicht" hidden={ansicht !== 'akte'}>
                <AkteAnsicht akte={g.akte} onBeleg={setBeleg} />
              </div>
              <div className="ansicht" hidden={ansicht !== 'brief'}>
                <BriefAnsicht
                  brief={g.brief}
                  onBeleg={setBeleg}
                  onAnhaengen={() => {
                    setAktenOffen(false)
                    g.haengeBrief()
                  }}
                />
              </div>
              <div className="ansicht" hidden={ansicht !== 'fall'}>
                <FallPanel person={person} />
              </div>
              <div className="ansicht" hidden={ansicht !== 'suche'}>
                <SearchPanel beispiele={person.beispiele} startAnfrage={suchStart} aktiv={ansicht === 'suche'} />
              </div>
              <p className="akte-fuss nicht-drucken">
                {ansicht === 'suche' ? (
                  <button type="button" className="verweis-knopf" onClick={() => setAnsicht('akte')}>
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
          hidden={!mitAkte}
          aria-expanded={aktenOffen}
          aria-controls="akte"
          onClick={() => setAktenOffen(true)}
        >
          <Icon name={ROUTE[route.aktuell].icon} size={20} />
          <span className="streifen__text">{streifenText(route.aktuell)}</span>
          <span className="streifen__hinweis">Akte öffnen</span>
        </button>
      </div>
      </main>
      <footer className="fuss nicht-drucken">
        <p>Prototyp der KI Challenge 2026. Kein offizielles Angebot. Beispielperson: {person.name} (erfunden).</p>
      </footer>
      <Rail beleg={beleg} onSchliessen={belegSchliessen} />
      <Einstellungen offen={einstellungen} onSchliessen={einstellungenSchliessen} schrift={schrift} onSchrift={onSchrift} g={g} />
      {praesentation && <BackendStatus />}
      {praesentation && <Praesenterleiste aktuell={route.aktuell} onSchritt={stationWaehlen} onZuruecksetzen={zuruecksetzenAlles} />}
    </div>
  )
}
