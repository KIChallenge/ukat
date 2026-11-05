import { Search } from 'lucide-react'
import { useState } from 'react'
import { beschreibeFehler, darfWiederholen, sucheWissen } from '../api.js'
import { lesbar, teileNachTreffern } from '../text.js'
import QuellenKarte from './QuellenKarte.jsx'

// Hat der Lotse keine belegte Antwort, kann man selbst in die Fundstellen schauen. Das sind Originalauszüge aus
// der Suche, keine geprüfte Antwort; die Oberfläche sagt das ausdrücklich.
export default function QuellenSuche({ frage }) {
  const [zustand, setZustand] = useState({ status: 'bereit' }) // bereit | laedt | ok | fehler

  // Markiert nur die tragenden Wörter der Frage, nicht „ich“, „wie“, „eine“ …
  const suchwoerter = frage
    .split(/\s+/)
    .map((wort) => wort.replace(/[^\p{L}\p{N}-]/gu, ''))
    .filter((wort) => wort.length >= 5)
    .join(' ')

  async function suchen() {
    if (zustand.status === 'laedt') return
    setZustand({ status: 'laedt' })
    try {
      setZustand({ status: 'ok', daten: await sucheWissen(frage) })
    } catch (error) {
      setZustand({ status: 'fehler', message: beschreibeFehler(error), wiederholbar: darfWiederholen(error) })
    }
  }

  if (zustand.status === 'bereit' || zustand.status === 'laedt') {
    return (
      <p>
        <button type="button" className="knopf knopf--rahmen" disabled={zustand.status === 'laedt'} onClick={suchen}>
          <Search aria-hidden="true" />
          {zustand.status === 'laedt' ? 'Durchsucht die Quellen …' : 'Selbst in den Quellen nachsehen'}
        </button>
      </p>
    )
  }

  if (zustand.status === 'fehler') {
    return (
      <div className="meldung meldung--fehler" role="alert">
        <div>
          <p>{zustand.message}</p>
          {zustand.wiederholbar && (
            <button type="button" className="knopf knopf--rahmen" onClick={suchen}>
              Erneut versuchen
            </button>
          )}
        </div>
      </div>
    )
  }

  const { fundstellen, nurStichwoerter, nichtDurchsuchbar } = zustand.daten

  return (
    <section className="fundstellen" aria-label="Fundstellen in den Quellen">
      {fundstellen.length === 0 ? (
        <p className="fundstellen__hinweis">
          Keine passenden Fundstellen gefunden.
          {nichtDurchsuchbar && ' Nicht alle Quellen waren durchsuchbar; das heißt nicht, dass es dazu nichts gibt.'}
        </p>
      ) : (
        <>
          <p className="fundstellen__hinweis">
            Fundstellen zu Ihrer Frage. Das sind Originalauszüge aus den Quellen, keine geprüfte Antwort.
            {nurStichwoerter && ' Die Suche lief nur über Stichwörter.'}
          </p>
          <ol className="quellen__liste">
            {fundstellen.map((fundstelle) => (
              <QuellenKarte
                key={fundstelle.id}
                fundstelle={fundstelle}
                teile={teileNachTreffern(lesbar(fundstelle.auszug), suchwoerter)}
              />
            ))}
          </ol>
        </>
      )}
    </section>
  )
}
