import { anredeZu } from '../konto.js'
import Markenzeichen from './Markenzeichen.jsx'

// Einstiege wie im Gespräch: Lebenslagen, auf die der Lotse mit Rückfragen antwortet, und eine klare Sachfrage.
const STANDARD = [
  'Meine Mutter braucht Hilfe im Alltag',
  'Ich habe einen Entlassungsbrief bekommen',
  'Ich möchte etwas für meine Gesundheit tun',
  'Was ist Pflegegeld?',
]

// Leerer Chat: Begrüßung, Eingabefeld in der Mitte, Beispielfragen darunter.
export default function Willkommen({ konto, persona, laeuft, onFrage, children }) {
  const anrede = anredeZu(konto)
  const vorschlaege = [...new Set([...STANDARD, ...(persona.fragen ?? [])])].slice(0, 4)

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
