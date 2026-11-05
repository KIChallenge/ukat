import { lesbar, teileNachTreffern } from '../text.js'
import MehrLesen from './MehrLesen.jsx'
import MerkenKnopf from './MerkenKnopf.jsx'

// Eine Fundstelle: Titel, Originalauszug (Suchwörter markiert) und Quellenangabe.
// Der Auszug ist Klartext. React setzt Text automatisch sicher ein; niemals dangerouslySetInnerHTML verwenden.
export default function HitCard({ fundstelle, query }) {
  const teile = teileNachTreffern(lesbar(fundstelle.auszug), query)

  return (
    <li className="treffer">
      <h3 className="treffer__titel">{fundstelle.titel}</h3>
      <p className="treffer__auszug">
        {teile.map((teil, index) =>
          teil.treffer ? <mark key={index}>{teil.text}</mark> : <span key={index}>{teil.text}</span>,
        )}
      </p>
      <MehrLesen fundstelle={fundstelle} />
      <p className="treffer__quelle">Quelle: {fundstelle.zitat}</p>
      <MerkenKnopf fundstelle={fundstelle} />
    </li>
  )
}
