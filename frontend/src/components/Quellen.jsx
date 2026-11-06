import { BookOpen, ChevronDown } from 'lucide-react'
import { quellenNummer } from '../markdown.js'
import { markiereBelege } from '../text.js'
import QuellenKarte from './QuellenKarte.jsx'

// Aufklappbare Quellenliste unter einer Antwort. Zugeklappt zeigt sie die Titel, aufgeklappt die Auszüge mit den
// vom Backend geprüften Belegstellen (markiert) und „Mehr lesen“.
export default function Quellen({ quellen, aussagen, offen, onUmschalten, ankerPraefix, hervorgehoben }) {
  const titel = [...new Set(quellen.map((quelle) => quelle.titel).filter(Boolean))]
  const listenId = `${ankerPraefix}-liste`
  const quellenIds = quellen.map((quelle) => quelle.id)

  return (
    <section className="quellen" aria-label="Quellen">
      <button
        type="button"
        className="quellen__schalter"
        aria-expanded={offen}
        aria-controls={listenId}
        onClick={onUmschalten}
      >
        <BookOpen aria-hidden="true" />
        <span className="quellen__anzahl">
          {quellen.length} {quellen.length === 1 ? 'Quelle' : 'Quellen'}
        </span>
        <span className="quellen__vorschau">{titel.join(' · ')}</span>
        <ChevronDown aria-hidden="true" className={`quellen__pfeil${offen ? ' quellen__pfeil--offen' : ''}`} />
      </button>

      {offen && (
        <ol className="quellen__liste" id={listenId}>
          {quellen.map((quelle) => {
            const belege = aussagen.filter((aussage) => aussage.quellen_id === quelle.id).map((aussage) => aussage.beleg)
            return (
              <QuellenKarte
                key={quelle.id}
                id={`${ankerPraefix}-${quelle.id}`}
                nummer={quellenNummer(quelle.id, quellenIds)}
                fundstelle={quelle}
                teile={markiereBelege(quelle.auszug, belege)}
                hervorgehoben={hervorgehoben === quelle.id}
              />
            )
          })}
        </ol>
      )}
    </section>
  )
}
