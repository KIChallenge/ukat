import { anredeZu } from '../konto.js'
import { personaZeile, willkommenFragen } from '../personas.js'
import Markenzeichen from './Markenzeichen.jsx'

// Leerer Chat: Begrüßung, Eingabefeld in der Mitte, Beispielfragen darunter.
export default function Willkommen({ konto, persona, laeuft, onFrage, children }) {
  const anrede = anredeZu(konto)
  const vorschlaege = willkommenFragen(persona)
  const lage = personaZeile(persona)

  return (
    <div className="willkommen">
      <div className="willkommen__inhalt">
        <Markenzeichen gross />
        <h2 className="willkommen__titel">{anrede ? `Guten Tag, ${anrede}` : 'Guten Tag'}</h2>
        {lage && <p className="willkommen__lage">{lage}</p>}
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
