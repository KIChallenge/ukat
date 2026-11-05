import { useEffect, useRef, useState } from 'react'
import { QUERY_MAX, QUERY_MIN, SPRACHEN, SUCHE_MAX_BYTES, beschreibeFehler, darfWiederholen, liveChatAntwort, stelleFrage, utf8Bytes } from '../api.js'
import { holeChat, holeModus } from '../replay/lotse.js'
import { neuerChatZustand } from '../stream/chat.js'
import { leseSpeicher, schreibeSpeicher } from '../storage.js'
import { pruefeGrenze } from '../grenze.js'
import AntwortAnzeige from './AntwortAnzeige.jsx'
import GrenzeKarte from './GrenzeKarte.jsx'
import StromAnzeige from './StromAnzeige.jsx'

// Fragefunktion: Frage eingeben -> Antwort mit geprüften Zitaten und Quellen.
// Zustände: idle, loading, ok (belegt oder nicht belegt), error. Bei 429 läuft eine Wartezeit herunter.
export default function AskPanel({ beispiele = [], demo, zeigeDemoSchalter = false, onDemoChange, onQuellenSuche }) {
  const [eingabe, setEingabe] = useState('')
  const [eingabeFehler, setEingabeFehler] = useState('')
  const [state, setState] = useState({ status: 'idle' })
  // Sprachwunsch für die zusätzliche, gekennzeichnete Erklärung (Zitate bleiben immer deutsch)
  const [sprache, setSprache] = useState(() => {
    const gemerkt = leseSpeicher('sv.sprache')
    return SPRACHEN.some((s) => s.code === gemerkt) ? gemerkt : 'de'
  })
  const [leicht, setLeicht] = useState(() => leseSpeicher('sv.leicht') === '1')
  const [wartezeit, setWartezeit] = useState(0) // Sekunden bis „Erneut versuchen“ wieder geht (429)
  const abbruchRef = useRef(null) // bricht einen laufenden Strom ab (Stopp, neue Frage)

  // Sekundentakt nur solange eine Wartezeit läuft; die Aufräumfunktion stoppt den Timer sicher
  useEffect(() => {
    if (wartezeit <= 0) return undefined
    const timer = setTimeout(() => setWartezeit(wartezeit - 1), 1000)
    return () => clearTimeout(timer)
  }, [wartezeit])

  async function frageStellen(text, schritt) {
    if (state.status === 'loading' || state.status === 'strom') return

    const frage = text.trim()
    if (frage.length < QUERY_MIN || frage.length > QUERY_MAX) {
      setEingabeFehler(`Bitte ${QUERY_MIN} bis ${QUERY_MAX} Zeichen eingeben.`)
      return
    }
    // Das Backend sucht mit dem Fragetext; die Suche erlaubt höchstens 512 Bytes (Umlaute zählen doppelt).
    if (utf8Bytes(frage) > SUCHE_MAX_BYTES) {
      setEingabeFehler('Die Frage ist zu lang. Bitte kürzen Sie sie.')
      return
    }

    setEingabeFehler('')
    setWartezeit(0)
    // Grenze zuerst: Medizin- und Anspruchsfragen werden nicht gesendet
    const grenze = pruefeGrenze(frage)
    if (grenze) {
      setState({ status: 'grenze', frage, grenze })
      return
    }
    if (schritt) return strom(frage, schritt)
    setState({ status: 'loading', frage })
    try {
      const daten = await stelleFrage(frage, { demo, sprache, leichteSprache: leicht })
      setState({ status: 'ok', frage, daten, demo, erklaerungGewuenscht: sprache !== 'de' || leicht })
    } catch (error) {
      setWartezeit(error.status === 429 ? (error.retryAfter ?? 60) : 0)
      setState({
        status: 'error',
        frage,
        message: beschreibeFehler(error, 'ki'),
        nichtVerfuegbar: error.status === 404,
        wiederholbar: darfWiederholen(error),
      })
    }
  }

  // Skriptschritt: Antwort als Ereignisstrom, aus der Aufzeichnung (Standard) oder live (Taste L).
  // Nach Fehler, Abbruch oder Zeitlimit verschwindet alles Vorläufige; die Frage bleibt im Feld.
  async function strom(frage, schritt) {
    const abbruch = new AbortController()
    abbruchRef.current = abbruch
    setState({ status: 'strom', frage, zustand: neuerChatZustand(), aufgezeichnet: holeModus() === 'replay' })
    try {
      const { zustand, aufgezeichnet } = await holeChat({
        schritt,
        signal: abbruch.signal,
        onZustand: (z) => setState((alt) => (alt.status === 'strom' ? { ...alt, zustand: z } : alt)),
        live: () => liveChatAntwort({ frage, ...(sprache !== 'de' && { sprache }), ...(leicht && { leichte_sprache: true }) }, abbruch.signal),
      })
      if (zustand.erfolg) {
        setState({ status: 'ok', frage, daten: zustand.ergebnis, demo: false, aufgezeichnet, erklaerungGewuenscht: false })
      } else if (zustand.abgebrochen) {
        setState({ status: 'idle' })
      } else {
        const code = Number(zustand.fehler?.code)
        setState({
          status: 'error',
          frage,
          message: code ? beschreibeFehler({ status: code }, 'ki') : 'Die Antwort wurde unterbrochen. Ihre Frage bleibt erhalten, bitte erneut versuchen.',
          wiederholbar: true,
          schritt,
        })
      }
    } catch (error) {
      setState({ status: 'error', frage, message: beschreibeFehler(error, 'ki'), wiederholbar: darfWiederholen(error) && error.code !== 'nicht_aufgezeichnet', schritt })
    }
  }

  function beiAbsenden(event) {
    event.preventDefault()
    frageStellen(eingabe)
  }

  // Strg+Enter sendet, normales Enter macht einen Zeilenumbruch
  function beiTaste(event) {
    if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
      event.preventDefault()
      frageStellen(eingabe)
    }
  }

  function beispielWaehlen(beispiel) {
    setEingabe(beispiel.text)
    frageStellen(beispiel.text, beispiel.schritt)
  }

  function demoEinschaltenUndWiederholen() {
    onDemoChange(true)
    // demo ist erst nach dem nächsten Rendern true; deshalb die Anfrage direkt mit demo=true
    setState({ status: 'loading', frage: state.frage })
    stelleFrage(state.frage, { demo: true }).then((daten) => setState({ status: 'ok', frage: state.frage, daten, demo: true }))
  }

  const laeuft = state.status === 'loading' || state.status === 'strom'

  return (
    <section aria-labelledby="frage-titel">
      <h2 id="frage-titel">Frage stellen</h2>

      <form className="suche" onSubmit={beiAbsenden}>
        <label htmlFor="frage">Ihre Frage</label>
        <textarea
          id="frage"
          rows={3}
          value={eingabe}
          onChange={(event) => setEingabe(event.target.value)}
          onKeyDown={beiTaste}
          maxLength={QUERY_MAX}
          placeholder="z. B. Was ist Rehabilitationsgeld?"
          aria-invalid={eingabeFehler ? 'true' : 'false'}
          aria-describedby={`frage-hilfe${eingabeFehler ? ' frage-fehler' : ''}`}
        />
        <p id="frage-hilfe" className="hinweis hinweis--eng">
          Nur erfundene Beispiele eingeben, keine echten persönlichen Daten (Namen, Versicherungsnummern, Befunde). Die
          Frage wird zur Beantwortung an einen KI-Dienst übertragen. {eingabe.length}/{QUERY_MAX}
        </p>
        {eingabeFehler && (
          <p id="frage-fehler" className="suche__fehler" role="alert">
            {eingabeFehler}
          </p>
        )}
        <div className="sprache">
          <label htmlFor="sprache">Erklärung zusätzlich in</label>
          <select
            id="sprache"
            value={sprache}
            onChange={(event) => {
              setSprache(event.target.value)
              schreibeSpeicher('sv.sprache', event.target.value)
            }}
          >
            {SPRACHEN.map((s) => (
              <option key={s.code} value={s.code} lang={s.code}>
                {s.code === 'de' ? 'Deutsch (keine zusätzliche Erklärung)' : s.name}
              </option>
            ))}
          </select>
          <label className="sprache__leicht">
            <input
              type="checkbox"
              checked={leicht}
              onChange={(event) => {
                setLeicht(event.target.checked)
                schreibeSpeicher('sv.leicht', event.target.checked ? '1' : '0')
              }}
            />{' '}
            Einfache Sprache
          </label>
        </div>
        {demo && (sprache !== 'de' || leicht) && (
          <p className="hinweis hinweis--eng">Im Demo-Modus gibt es die Erklärung nicht, nur die aufgezeichnete deutsche Antwort.</p>
        )}
        <button type="submit" disabled={laeuft}>
          {laeuft ? 'Antwort wird erstellt …' : 'Frage stellen'}
        </button>
      </form>

      <p className="beispiele">
        Beispielfragen:{' '}
        {beispiele.map((beispiel) => (
          <button
            key={beispiel.text}
            type="button"
            className="beispiele__knopf"
            disabled={laeuft}
            onClick={() => beispielWaehlen(beispiel)}
          >
            {beispiel.text}
          </button>
        ))}
      </p>

      {zeigeDemoSchalter && (
        <p className="beispiele">
          Fehlerfälle zum Üben (nur Präsentation, synthetisch):{' '}
          {[
            ['test-fehler', 'Fehler nach Beginn'],
            ['test-abbruch', 'Strom bricht ab'],
            ['test-grenze', 'Grenze ohne Erklärung'],
          ].map(([schritt, titel]) => (
            <button key={schritt} type="button" className="beispiele__knopf" disabled={laeuft} onClick={() => frageStellen('Was ist Pflegegeld?', schritt)}>
              {titel}
            </button>
          ))}
        </p>
      )}

      {zeigeDemoSchalter && (
        <label className="demo-schalter">
          <input type="checkbox" checked={demo} onChange={(event) => onDemoChange(event.target.checked)} /> Demo-Modus:
          aufgezeichnete Antworten (ohne KI-Dienst, zum Üben und bei Ausfall)
        </label>
      )}

      <div className="ergebnisse" aria-live="polite">
        {state.status === 'loading' && (
          <p className="meldung">Antwort auf „{state.frage}“ wird erstellt … das kann bis zu einer Minute dauern.</p>
        )}

        {state.status === 'strom' && (
          <StromAnzeige zustand={state.zustand} aufgezeichnet={state.aufgezeichnet} onStopp={() => abbruchRef.current?.abort()} />
        )}

        {state.status === 'error' && (
          <div className="meldung meldung--fehler">
            <p>{state.message}</p>
            {wartezeit > 0 && <p>Erneut möglich in {wartezeit} s.</p>}
            {state.wiederholbar && (
              <button type="button" disabled={wartezeit > 0} onClick={() => frageStellen(state.frage, state.schritt)}>
                Erneut versuchen
              </button>
            )}{' '}
            {state.nichtVerfuegbar && (
              <button type="button" onClick={demoEinschaltenUndWiederholen}>
                Demo-Modus einschalten
              </button>
            )}
          </div>
        )}

        {state.status === 'grenze' && (
          <GrenzeKarte
            grenze={state.grenze}
            frage={state.frage}
            onUmformulieren={() => document.getElementById('frage')?.focus()}
          />
        )}

        {state.status === 'ok' && (
          <AntwortAnzeige
            daten={state.daten}
            demo={state.demo}
            erklaerungGewuenscht={state.erklaerungGewuenscht}
            aufgezeichnet={state.aufgezeichnet}
            onQuellenSuche={() => onQuellenSuche(state.frage)} />
        )}
      </div>
    </section>
  )
}
