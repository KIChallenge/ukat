import { anredeZu } from '../konto.js'
import Markenzeichen from './Markenzeichen.jsx'

// Allgemeine Beispielfragen, ergänzt um die der Beispielperson. Alle liefern mit dem Live-Backend Belege.
const STANDARD = [
  'Was ist Rehabilitationsgeld?',
  'Wie beantrage ich eine Kur oder Rehabilitation?',
  'Welche Vorsorgeuntersuchungen gibt es?',
  'Was ist Pflegegeld?',
]

// Leerer Chat: Begrüßung, Eingabefeld in der Mitte, Beispielfragen darunter.
export default function Willkommen({ konto, persona, laeuft, onFrage, children }) {
  const anrede = anredeZu(konto)
  const vorschlaege = [...new Set([...(persona.fragen ?? []), ...STANDARD])].slice(0, 4)

  return (
    <div className="willkommen">
      <div className="willkommen__inhalt">
        <Markenzeichen gross />
        <h2 className="willkommen__titel">{anrede ? `Guten Tag, ${anrede}` : 'Guten Tag'}</h2>
        <p className="willkommen__frage">Wobei darf ich Sie unterstützen?</p>

        {children}

        <ul className="vorschlaege" aria-label="Beispielfragen">
          {vorschlaege.map((vorschlag) => (
            <li key={vorschlag}>
              <button type="button" className="vorschlag" disabled={laeuft} onClick={() => onFrage(vorschlag)}>
                {vorschlag}
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
