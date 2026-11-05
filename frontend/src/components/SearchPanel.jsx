import { useEffect, useState } from 'react'
import { QUERY_MIN, SUCHE_MAX_BYTES, beschreibeFehler, darfWiederholen, getHealth, sucheWissen, utf8Bytes } from '../api.js'
import HitCard from './HitCard.jsx'

// Suchformular + Ergebnisliste. Zustände: idle (noch nichts gesucht), loading, ok, error.
// beispiele: Suchbegriffe als Schnellauswahl, passend zur angemeldeten Person.
// startAnfrage: { text, nummer } von außen (z. B. „In den Quellen suchen“ aus der Fragefunktion); die Nummer
// ändert sich bei jedem Klick, damit derselbe Text erneut gesucht werden kann.
export default function SearchPanel({ beispiele = [], startAnfrage = null, aktiv = true }) {
  const [eingabe, setEingabe] = useState('')
  const [eingabeFehler, setEingabeFehler] = useState('') // Prüfung VOR dem Senden
  const [state, setState] = useState({ status: 'idle' })
  const [wissenFehlt, setWissenFehlt] = useState(false)

  // HTTP 200 heißt nicht „bereit“: nur ein ausdrückliches knowledge_ready zählt. Ist /health selbst nicht erreichbar,
  // wissen wir nichts Sicheres und zeigen auch nichts an (die Suche meldet ihren Fehler dann selbst).
  function pruefeWissen() {
    getHealth()
      .then((health) => setWissenFehlt(!health.wissenBereit))
      .catch(() => setWissenFehlt(false))
  }

  // Erst prüfen, wenn die Suche wirklich geöffnet wird (nicht schon beim Laden der Seite: so bleibt die Wiedergabe netzfrei)
  useEffect(() => {
    if (aktiv) pruefeWissen()
  }, [aktiv])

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
    if (query.length < QUERY_MIN) {
      setEingabeFehler(`Bitte mindestens ${QUERY_MIN} Zeichen eingeben.`)
      return
    }
    if (utf8Bytes(query) > SUCHE_MAX_BYTES) {
      setEingabeFehler('Der Suchbegriff ist zu lang. Bitte kürzen Sie ihn.')
      return
    }

    setEingabeFehler('')
    setState({ status: 'loading', query })
    pruefeWissen()
    try {
      const data = await sucheWissen(query)
      setState({ status: 'ok', query, data })
    } catch (error) {
      setState({ status: 'error', query, message: beschreibeFehler(error), wiederholbar: darfWiederholen(error) })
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
            maxLength={SUCHE_MAX_BYTES}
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
        {wissenFehlt && <p className="meldung">Wissensbasis nicht verfügbar</p>}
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
        {state.wiederholbar && (
          <button type="button" onClick={erneut}>
            Erneut versuchen
          </button>
        )}
      </div>
    )
  }

  const { fundstellen, altbestand, nurStichwoerter, nichtDurchsuchbar } = state.data
  const hinweise = (
    <>
      {altbestand && <p className="hinweis">Eingeschränkter Bestand: nur PDF-Quellen</p>}
      {nurStichwoerter && <p className="hinweis">Eingeschränkte Suche: nur Stichwörter</p>}
    </>
  )

  if (fundstellen.length === 0) {
    return (
      <>
        {hinweise}
        <p className="meldung">
          {nichtDurchsuchbar
            ? 'Keine Fundstelle gefunden, einige Quellen sind derzeit nicht durchsuchbar'
            : 'Keine passende Fundstelle gefunden. Versuchen Sie einen anderen Suchbegriff.'}
        </p>
      </>
    )
  }

  return (
    <>
      {hinweise}
      <h3 className="ergebnisse__titel">
        {fundstellen.length === 1 ? '1 Fundstelle' : `${fundstellen.length} Fundstellen`} für „{state.query}“
      </h3>
      <ul className="trefferliste">
        {fundstellen.map((fundstelle, index) => (
          <HitCard key={`${fundstelle.id}-${index}`} fundstelle={fundstelle} query={state.query} />
        ))}
      </ul>
      <p className="hinweis">
        Fundstellen sind keine bestätigten Leistungsansprüche. Die Suche ist keine Anspruchsprüfung und keine medizinische
        Beratung. Quellen können unvollständig sein.
      </p>
    </>
  )
}
