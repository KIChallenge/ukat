import { useEffect, useRef, useState } from 'react'
import { QUERY_MAX } from '../api.js'
import { START_CHIPS } from '../gespraech/skript.js'
import { tagesBeschriftung, tagesSchluessel } from '../gespraech/verlauf.js'
import Icon from './Icon.jsx'
import Nachricht from './Nachricht.jsx'
import StromAnzeige from './StromAnzeige.jsx'

// Beginn dieser Sitzung: Die Begrüßung der Lotsin ist immer die erste Nachricht und wird nicht gespeichert.
const START_ZEIT = new Date().toISOString()
const MAX_CHIPS = 3 // höchstens drei Antworten auf einmal; weitere stehen unter „Weitere Antworten“

const wenigBewegung = () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

// Das Gespräch: scrollbares Protokoll (role="log", mit der Tastatur erreichbar) und die Eingabe darunter.
// Eingabe = Büroklammer, ein Feld, ein Senden-Knopf, eine kurze Datenschutzzeile. Alles Technische steht in den Einstellungen.
export default function Gespraech({ g, person, onQuellenSuche, onBeleg, onAkteOeffnen }) {
  const logRef = useRef(null)
  const ersterLauf = useRef(true)
  const [eingabe, setEingabe] = useState('')
  const [eingabeFehler, setEingabeFehler] = useState('')
  const { nachrichten, live } = g

  const begruessung = {
    id: 'begruessung',
    rolle: 'lotse',
    zeit: START_ZEIT,
    text: `${person.begruessung} ${person.situation ? `Beispielsituation: ${person.situation} ` : ''}Erzählen Sie mir kurz, was Sie brauchen, oder wählen Sie eine Frage.`,
    warum: null,
    karten: [],
    chips: null,
    anhang: null,
    aufgezeichnet: false,
  }
  const alle = [begruessung, ...nachrichten]
  const letzteLotsin = alle.map((n) => n.rolle).lastIndexOf('lotse')
  const chips = nachrichten.length === 0 ? START_CHIPS : alle[letzteLotsin]?.chips

  // Nach jeder neuen Nachricht sanft ans Ende gleiten (ohne Bewegung, falls reduzierte Bewegung gewünscht ist)
  useEffect(() => {
    const log = logRef.current
    if (!log) return
    log.scrollTo({ top: log.scrollHeight, behavior: ersterLauf.current || wenigBewegung() ? 'instant' : 'smooth' })
    ersterLauf.current = false
  }, [nachrichten.length, live, chips])

  async function absenden(event) {
    event?.preventDefault()
    if (live) return
    const text = eingabe
    setEingabe('')
    setEingabeFehler('')
    const ergebnis = await g.sende(text)
    if (!ergebnis.ok) {
      setEingabe(ergebnis.behalte ?? text) // bei Fehlern bleibt die Eingabe erhalten
      if (ergebnis.fehler) setEingabeFehler(ergebnis.fehler)
    }
  }

  // Enter sendet, Umschalt+Enter macht einen Zeilenumbruch
  function beiTaste(event) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      absenden()
    }
  }

  let letzterTag = null
  const eintraege = []
  alle.forEach((n) => {
    const tag = tagesSchluessel(n.zeit)
    if (tag !== letzterTag) {
      eintraege.push(
        <li key={`tag-${tag}`} className="msg msg--datum">
          <span>{tagesBeschriftung(n.zeit)}</span>
        </li>,
      )
      letzterTag = tag
    }
    eintraege.push(<Nachricht key={n.id} nachricht={n} brief={g.brief} onQuellenSuche={onQuellenSuche} onBeleg={onBeleg} onAkteOeffnen={onAkteOeffnen} />)
  })

  return (
    <section className="pane pane--gespraech" aria-label="Gespräch">
      <h1 className="nur-lesen">SV-Lotse: Ihr Gespräch</h1>

      <div ref={logRef} className="log" role="log" aria-live="polite" aria-relevant="additions" aria-label="Gespräch" tabIndex={0}>
        <ul className="log__liste">
          {eintraege}
          {live && !live.strom && (
            <li className="msg msg--lotse" role="status">
              <span className="avatar" aria-hidden="true">
                L
              </span>
              <div className="blase blase--lotse">
                <div className="skelett" aria-hidden="true">
                  <span />
                  <span />
                  <span />
                </div>
                <p className="skelett__text">{live.text}</p>
              </div>
            </li>
          )}
          {live?.strom && (
            <li className="msg msg--lotse">
              <span className="avatar" aria-hidden="true">
                L
              </span>
              <div className="blase blase--lotse">
                <StromAnzeige zustand={live.zustand} aufgezeichnet={live.aufgezeichnet} onStopp={g.stopp} />
              </div>
            </li>
          )}
        </ul>
        {chips && !live && <ChipListe key={chips[0]?.id} chips={chips} onWahl={g.waehleChip} />}
      </div>

      <form className="composer nicht-drucken" onSubmit={absenden}>
        {(eingabeFehler || g.wartezeit > 0) && (
          <p className={g.wartezeit > 0 ? 'composer__warten' : 'suche__fehler'} role={g.wartezeit > 0 ? 'status' : 'alert'}>
            {g.wartezeit > 0 ? `Eine Frage pro Minute: Sie können in ${g.wartezeit} Sekunden wieder senden.` : eingabeFehler}
          </p>
        )}
        <label className="nur-lesen" htmlFor="frage">
          Ihre Nachricht
        </label>
        <div className="composer__zeile">
          <button
            type="button"
            className="composer__knopf"
            aria-label={g.brief ? 'Beispielbrief ist schon angehängt' : 'Beispielbrief anhängen (erfunden)'}
            onClick={g.haengeBrief}
            disabled={!!live || !!g.brief}
          >
            <Icon name="paperclip" size={22} />
          </button>
          <textarea
            id="frage"
            rows={1}
            value={eingabe}
            onChange={(event) => setEingabe(event.target.value)}
            onKeyDown={beiTaste}
            maxLength={QUERY_MAX}
            placeholder="Schreiben Sie hier"
            aria-invalid={eingabeFehler ? 'true' : 'false'}
            aria-describedby="frage-hilfe"
          />
          <button type="submit" className="composer__senden" aria-label="Senden" disabled={!!live || g.wartezeit > 0}>
            <Icon name="send" size={22} />
          </button>
        </div>
        <details className="datenschutz">
          <summary id="frage-hilfe">Nur erfundene Beispiele eingeben.</summary>
          <p>
            Bitte geben Sie keine echten persönlichen Daten ein. Freie Fragen werden an einen Dienst mit künstlicher Intelligenz
            (KI) übertragen. Die Auswahlknöpfe und der Beispielbrief bleiben auf Ihrem Gerät.
          </p>
        </details>
      </form>
    </section>
  )
}

// Antwortknöpfe: höchstens drei auf einmal, jeder in einfachem Deutsch, am Handy über die ganze Breite
function ChipListe({ chips, onWahl }) {
  const [mehr, setMehr] = useState(false)
  const sichtbar = mehr ? chips : chips.slice(0, MAX_CHIPS)
  return (
    <div className="chips" role="group" aria-label="Antworten zur Auswahl">
      {sichtbar.map((chip) => (
        <button key={chip.id} type="button" className="chip" onClick={() => onWahl(chip)}>
          {chip.label}
        </button>
      ))}
      {!mehr && chips.length > MAX_CHIPS && (
        <button type="button" className="chip chip--mehr" onClick={() => setMehr(true)}>
          Weitere Antworten
        </button>
      )}
    </div>
  )
}
