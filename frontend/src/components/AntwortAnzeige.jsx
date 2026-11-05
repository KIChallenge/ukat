import { lesbar, markiereBelege } from '../text.js'
import MehrLesen from './MehrLesen.jsx'
import MerkenKnopf from './MerkenKnopf.jsx'

// Zeigt die Antwort des Assistenten: Text mit Quellenverweisen [Q1], darunter die Quellenkarten.
// Alles wird als Text bzw. React-Element gerendert, nie als HTML.
export default function AntwortAnzeige({ daten, demo, onQuellenSuche }) {
  const belegt = daten.status === 'belegt'

  return (
    <article className={`antwort antwort--${belegt ? 'belegt' : 'offen'}`} aria-label="Antwort">
      <p className="antwort__status">
        <span className="abzeichen">{belegt ? 'Belegt durch Quellen' : 'Nicht belegt'}</span>
        {demo && <span className="abzeichen abzeichen--demo">Aufgezeichnete Fundstellen, nicht live</span>}
      </p>

      {daten.antwort.split(/\n\s*\n/).map((absatz, index) => (
        <p key={index} className="antwort__text">
          {mitQuellenVerweisen(lesbar(absatz))}
        </p>
      ))}

      {!belegt && (
        <>
          <p className="hinweis hinweis--eng">
            „Nicht belegt“ heißt nur: In den durchsuchten Quellen steht dazu nichts Passendes. Es heißt nicht, dass es die
            Leistung oder Regel nicht gibt. Fragen Sie im Zweifel die zuständige Stelle.
          </p>
          <p>
            <button type="button" onClick={onQuellenSuche}>
              In den Quellen suchen
            </button>
          </p>
        </>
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
  const teile = markiereBelege(quelle.auszug, belege)

  return (
    <li id={`quelle-${quelle.id}`} className="treffer">
      <h4 className="treffer__titel">
        <span className="verweis verweis--kennung">{quelle.id}</span> {quelle.titel}
      </h4>
      <p className="treffer__auszug">
        {teile.map((teil, index) =>
          teil.treffer ? <mark key={index}>{teil.text}</mark> : <span key={index}>{teil.text}</span>,
        )}
      </p>
      <MehrLesen fundstelle={quelle} />
      <p className="treffer__quelle">Quelle: {quelle.zitat}</p>
      <MerkenKnopf fundstelle={quelle} />
    </li>
  )
}
