import MehrLesen from './MehrLesen.jsx'

// Eine Fundstelle: Nummer, Titel, Originalauszug (markierte Teile), „Mehr lesen“, Quellenangabe.
// Der Auszug ist Klartext; React setzt Text sicher ein (kein dangerouslySetInnerHTML).
export default function QuellenKarte({ id, nummer, fundstelle, teile, hervorgehoben = false }) {
  return (
    <li id={id} className={`quelle${hervorgehoben ? ' quelle--hervorgehoben' : ''}`}>
      <p className="quelle__kopf">
        {nummer && <span className="quelle__nummer">{nummer}</span>}
        <span className="quelle__titel">{fundstelle.titel || 'Ohne Titel'}</span>
      </p>
      <p className="quelle__auszug">
        {teile.map((teil, index) =>
          teil.treffer ? <mark key={index}>{teil.text}</mark> : <span key={index}>{teil.text}</span>,
        )}
      </p>
      <MehrLesen fundstelle={fundstelle} />
      {fundstelle.zitat && <p className="quelle__zitat">Quelle: {fundstelle.zitat}</p>}
    </li>
  )
}
