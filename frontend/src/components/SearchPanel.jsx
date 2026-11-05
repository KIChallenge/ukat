import { useEffect, useState } from 'react'
import { QUERY_MAX, QUERY_MIN, beschreibeFehler, sucheLeistungen } from '../api.js'
import HitCard from './HitCard.jsx'

// Suchformular + Ergebnisliste. Zustände: idle (noch nichts gesucht), loading, ok, error.
// beispiele: Suchbegriffe als Schnellauswahl, passend zur angemeldeten Person.
// startAnfrage: { text, nummer } von außen (z. B. „In den Quellen suchen“ aus der Fragefunktion); die Nummer
// ändert sich bei jedem Klick, damit derselbe Text erneut gesucht werden kann.
export default function SearchPanel({ beispiele = [], startAnfrage = null }) {
  const [eingabe, setEingabe] = useState('')
  const [eingabeFehler, setEingabeFehler] = useState('') // Prüfung VOR dem Senden
  const [state, setState] = useState({ status: 'idle' })

  useEffect(() => {
    if (startAnfrage) {
      setEingabe(startAnfrage.text)
      suche(startAnfrage.text)
    }
    // suche absichtlich nicht in der Liste: nur bei einer neuen Anfrage von außen starten
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [startAnfrage])

  async function suche(text) {
    if (state.status === 'loading') return // wiederholtes Absenden verhindern

    const query = text.trim()
    if (query.length < QUERY_MIN || query.length > QUERY_MAX) {
      setEingabeFehler(`Bitte ${QUERY_MIN} bis ${QUERY_MAX} Zeichen eingeben.`)
      return
    }

    setEingabeFehler('')
    setState({ status: 'loading', query })
    try {
      const data = await sucheLeistungen(query)
      setState({ status: 'ok', query, data })
    } catch (error) {
      setState({ status: 'error', query, message: beschreibeFehler(error) })
    }
  }

  function beiAbsenden(event) {
    event.preventDefault() // sonst lädt der Browser die Seite neu
    suche(eingabe)
  }

  function beispielWaehlen(beispiel) {
    setEingabe(beispiel)
    suche(beispiel)
  }

  const laeuft = state.status === 'loading'

  return (
    <section aria-labelledby="suche-titel">
      <h2 id="suche-titel">Leistungen und Unterlagen suchen</h2>

      <form className="suche" role="search" onSubmit={beiAbsenden}>
        <label htmlFor="suchbegriff">Suchbegriff</label>
        <div className="suche__zeile">
          <input
            id="suchbegriff"
            type="search"
            value={eingabe}
            onChange={(event) => setEingabe(event.target.value)}
            maxLength={QUERY_MAX}
            placeholder="z. B. Rehabilitation"
            aria-invalid={eingabeFehler ? 'true' : 'false'}
            aria-describedby={eingabeFehler ? 'suchbegriff-fehler' : undefined}
            autoComplete="off"
          />
          <button type="submit" disabled={laeuft}>
            {laeuft ? 'Suche läuft …' : 'Suchen'}
          </button>
        </div>
        {eingabeFehler && (
          <p id="suchbegriff-fehler" className="suche__fehler" role="alert">
            {eingabeFehler}
          </p>
        )}
      </form>

      <p className="beispiele">
        Beispiele:{' '}
        {beispiele.map((beispiel) => (
          <button
            key={beispiel}
            type="button"
            className="beispiele__knopf"
            disabled={laeuft}
            onClick={() => beispielWaehlen(beispiel)}
          >
            {beispiel}
          </button>
        ))}
      </p>

      <div className="ergebnisse" aria-live="polite">
        <Ergebnisse state={state} erneut={() => suche(state.query)} />
      </div>
    </section>
  )
}

function Ergebnisse({ state, erneut }) {
  if (state.status === 'idle') return null

  if (state.status === 'loading') {
    return <p className="meldung">Suche nach „{state.query}“ läuft …</p>
  }

  if (state.status === 'error') {
    return (
      <div className="meldung meldung--fehler">
        <p>{state.message}</p>
        <button type="button" onClick={erneut}>
          Erneut versuchen
        </button>
      </div>
    )
  }

  const { hits, notice } = state.data
  if (hits.length === 0) {
    return (
      <p className="meldung">
        Keine passende Fundstelle gefunden. Versuche einen anderen Suchbegriff.
      </p>
    )
  }

  return (
    <>
      <h3 className="ergebnisse__titel">
        {hits.length === 1 ? '1 Fundstelle' : `${hits.length} Fundstellen`} für „{state.query}“
      </h3>
      <ul className="trefferliste">
        {hits.map((hit, index) => (
          <HitCard key={`${hit.source.document_id}-${hit.source.page}-${index}`} hit={hit} query={state.query} />
        ))}
      </ul>
      <p className="hinweis">
        Fundstellen sind keine bestätigten Leistungsansprüche. {notice}
      </p>
    </>
  )
}
