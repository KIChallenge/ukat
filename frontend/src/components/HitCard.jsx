import { lesbar, teileNachTreffern } from '../text.js'
import MerkenKnopf from './MerkenKnopf.jsx'

// Eine Fundstelle: Titel, Originalauszug (Suchwörter markiert) und Quellenangabe.
// Der Auszug ist Klartext. React setzt Text automatisch sicher ein; niemals dangerouslySetInnerHTML verwenden.
export default function HitCard({ hit, query }) {
  const { title, excerpt, source } = hit
  const teile = teileNachTreffern(lesbar(excerpt), query)

  return (
    <li className="treffer">
      <h3 className="treffer__titel">{title}</h3>
      <p className="treffer__auszug">
        {teile.map((teil, index) =>
          teil.treffer ? <mark key={index}>{teil.text}</mark> : <span key={index}>{teil.text}</span>,
        )}
      </p>
      <p className="treffer__quelle">
        Quelle: {source.filename} · PDF-Seite {source.page}
        <span title={`SHA-256: ${source.sha256}`}> · Prüfsumme {source.sha256.slice(0, 8)}…</span>
      </p>
      <MerkenKnopf treffer={hit} />
    </li>
  )
}
