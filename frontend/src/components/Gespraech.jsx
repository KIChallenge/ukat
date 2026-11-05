import { useEffect, useRef, useState } from 'react'
import { QUERY_MAX, SPRACHEN } from '../api.js'
import { START_CHIPS } from '../gespraech/skript.js'
import { formatZeit, tagesBeschriftung, tagesSchluessel } from '../gespraech/verlauf.js'
import Icon from './Icon.jsx'
import Nachricht from './Nachricht.jsx'
import StromAnzeige from './StromAnzeige.jsx'

// Beginn dieser Sitzung: Die Begrüßung der Lotsin ist immer die erste Nachricht und wird nicht gespeichert.
const START_ZEIT = new Date().toISOString()

// Das Gespräch: scrollbares Protokoll (role="log", mit der Tastatur erreichbar) und die Eingabe darunter.
export default function Gespraech({ g, person, onQuellenSuche, onBeleg }) {
  const logRef = useRef(null)
  const [eingabe, setEingabe] = useState('')
  const [eingabeFehler, setEingabeFehler] = useState('')
  const { nachrichten, live } = g

  // Nach jeder neuen Nachricht ans Ende springen (ohne Animation, falls reduzierte Bewegung gewünscht ist)
  useEffect(() => {
    const log = logRef.current
    if (log) log.scrollTop = log.scrollHeight
  }, [nachrichten.length, live])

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

  // Enter sendet, Strg+Enter ebenfalls, Umschalt+Enter macht einen Zeilenumbruch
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
    eintraege.push(<Nachricht key={n.id} nachricht={n} onQuellenSuche={onQuellenSuche} onBeleg={onBeleg} />)
  })

  return (
    <section className="pane pane--gespraech" aria-label="Gespräch">
      <div className="gespraech__kopf nicht-drucken">
        <h1 className="gespraech__titel">Ihr Gespräch mit dem Lotsen</h1>
        {nachrichten.length > 0 && (
          <button type="button" className="knopf--leise" onClick={g.loesche}>
            Gespräch löschen
          </button>
        )}
      </div>

      <div
        ref={logRef}
        className="log"
        role="log"
        aria-live="polite"
        aria-relevant="additions"
        aria-label="Gespräch"
        tabIndex={0}
      >
        <ul className="log__liste">
          {eintraege}
          {live && !live.strom && (
            <li className="msg msg--status" role="status">
              <span>{live.text}</span>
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
        {chips && !live && (
          <div className="chips" role="group" aria-label="Schnellantworten">
            {chips.map((chip) => (
              <button key={chip.id} type="button" className="chip" onClick={() => g.waehleChip(chip)}>
                {chip.label}
              </button>
            ))}
          </div>
        )}
      </div>

      <form className="composer nicht-drucken" onSubmit={absenden}>
        {(eingabeFehler || g.wartezeit > 0) && (
          <p className="suche__fehler" role="alert">
            {g.wartezeit > 0 ? `Erneut möglich in ${g.wartezeit} s.` : eingabeFehler}
          </p>
        )}
        <label className="nur-lesen" htmlFor="frage">
          Ihre Nachricht
        </label>
        <div className="composer__zeile">
          <button
            type="button"
            className="composer__knopf"
            aria-label="Beispielbrief anhängen (erfunden)"
            title="Hängt den mitgelieferten Beispielbrief an (erfunden). Eigene Dateien sind nicht möglich."
            onClick={g.haengeBrief}
            disabled={!!live}
          >
            <Icon name="paperclip" size={20} />
          </button>
          <textarea
            id="frage"
            rows={1}
            value={eingabe}
            onChange={(event) => setEingabe(event.target.value)}
            onKeyDown={beiTaste}
            maxLength={QUERY_MAX}
            placeholder="Ihre Frage oder Ihre Situation in einem Satz"
            aria-invalid={eingabeFehler ? 'true' : 'false'}
            aria-describedby="frage-hilfe"
          />
          <button type="submit" className="composer__senden" aria-label="Senden" disabled={!!live || g.wartezeit > 0}>
            <Icon name="send" size={20} />
          </button>
        </div>
        <div className="sprache">
          <label htmlFor="sprache">Erklärung zusätzlich in</label>
          <select id="sprache" value={g.sprache} onChange={(event) => g.setSprache(event.target.value)}>
            {SPRACHEN.map((s) => (
              <option key={s.code} value={s.code} lang={s.code}>
                {s.code === 'de' ? 'Deutsch (keine zusätzliche Erklärung)' : s.name}
              </option>
            ))}
          </select>
          <label className="sprache__leicht">
            <input type="checkbox" checked={g.leicht} onChange={(event) => g.setLeicht(event.target.checked)} /> Einfache Sprache
          </label>
        </div>
        <p id="frage-hilfe" className="hinweis hinweis--eng">
          Nur erfundene Beispiele eingeben, keine echten persönlichen Daten. Freie Fragen werden an einen KI-Dienst übertragen.
        </p>
      </form>
    </section>
  )
}
