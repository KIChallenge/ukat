import { lesbar, markiereBelege } from '../text.js'
import MerkenKnopf from './MerkenKnopf.jsx'

// Zeigt die Antwort des Assistenten: Text mit Quellenverweisen [Q1], darunter die Quellenkarten.
// Alles wird als Text bzw. React-Element gerendert, nie als HTML.
export default function AntwortAnzeige({ daten, demo, onQuellenSuche }) {
  const belegt = daten.status === 'belegt'

  return (
    <article className={`antwort antwort--${belegt ? 'belegt' : 'offen'}`} aria-label="Antwort">
      <p className="antwort__status">
        <span className="abzeichen">{belegt ? 'Belegt durch Quellen' : 'Nicht belegt'}</span>
        {demo && <span className="abzeichen abzeichen--demo">Aufgezeichnete Demo-Antwort, nicht live</span>}
      </p>

      {daten.antwort.split(/\n\s*\n/).map((absatz, index) => (
        <p key={index} className="antwort__text">
          {mitQuellenVerweisen(lesbar(absatz))}
        </p>
      ))}

      {!belegt && (
        <p>
          <button type="button" onClick={onQuellenSuche}>
            In den Quellen suchen
          </button>
        </p>
      )}

      {belegt && daten.quellen.length > 0 && (
        <section aria-label="Quellen">
          <h3 className="antwort__quellen-titel">Quellen</h3>
          <ul className="trefferliste">
            {daten.quellen.map((quelle) => (
              <QuellenKarte key={quelle.id} quelle={quelle} aussagen={daten.aussagen} />
            ))}
          </ul>
        </section>
      )}

      <p className="hinweis">
        {daten.hinweis}
        {daten.modell && <> Modell: {daten.modell}.</>}
      </p>
    </article>
  )
}

// Aus „… [Q1] …“ wird Text + Sprunglink zur Quellenkarte mit derselben ID.
function mitQuellenVerweisen(text) {
  return text.split(/(\[Q\d+\])/).map((teil, index) => {
    const treffer = teil.match(/^\[(Q\d+)\]$/)
    return treffer ? (
      <a key={index} className="verweis" href={`#quelle-${treffer[1]}`}>
        {teil}
      </a>
    ) : (
      <span key={index}>{teil}</span>
    )
  })
}

function QuellenKarte({ quelle, aussagen }) {
  const belege = aussagen.filter((aussage) => aussage.quellen_id === quelle.id).map((aussage) => aussage.beleg)
  const teile = markiereBelege(quelle.excerpt, belege)
  const { source } = quelle

  return (
    <li id={`quelle-${quelle.id}`} className="treffer">
      <h4 className="treffer__titel">
        <span className="verweis verweis--kennung">{quelle.id}</span> {quelle.title}
      </h4>
      <p className="treffer__auszug">
        {teile.map((teil, index) =>
          teil.treffer ? <mark key={index}>{teil.text}</mark> : <span key={index}>{teil.text}</span>,
        )}
      </p>
      <p className="treffer__quelle">
        Quelle: {source.filename} · PDF-Seite {source.page}
        <span title={`SHA-256: ${source.sha256}`}> · Prüfsumme {source.sha256.slice(0, 8)}…</span>
      </p>
      <MerkenKnopf treffer={quelle} />
    </li>
  )
}
