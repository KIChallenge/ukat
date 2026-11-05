import { useState } from 'react'
import { SPRACHEN } from '../api.js'
import { istPraesentation } from '../praesentation.js'
import { lesbar, markiereBelege } from '../text.js'
import MehrLesen from './MehrLesen.jsx'
import MerkenKnopf from './MerkenKnopf.jsx'
import { AufgezeichnetChip } from './ModusChip.jsx'

// Zeigt die Antwort des Assistenten: Text mit Quellenverweisen („Quelle 1“), darunter die Quellenkarten.
// Mehrere Quellen stehen in EINER Zeile „3 Quellen“, die sich öffnet; ein Verweis im Text öffnet sie ebenfalls.
// Alles wird als Text bzw. React-Element gerendert, nie als HTML.
export default function AntwortAnzeige({ daten, demo, aufgezeichnet = false, erklaerungGewuenscht = false, onQuellenSuche }) {
  const belegt = daten.status === 'belegt'
  const [quellenOffen, setQuellenOffen] = useState(false)
  const springe = (id) => {
    setQuellenOffen(true)
    setTimeout(() => document.getElementById(`quelle-${id}`)?.scrollIntoView({ block: 'nearest' }), 50)
  }

  return (
    <article className={`antwort antwort--${belegt ? 'belegt' : 'offen'}`} aria-label="Antwort">
      <p className="antwort__status">
        <span className="abzeichen">{belegt ? 'Belegt durch Quellen' : 'Nicht belegt'}</span>
        {demo && <span className="abzeichen abzeichen--demo">Aufgezeichnete Fundstellen, nicht live</span>}
        {aufgezeichnet && <AufgezeichnetChip hinweis="Inhalt aus einer echten Antwort, Zeitablauf nachgestellt" />}
      </p>

      {daten.antwort.split(/\n\s*\n/).map((absatz, index) => (
        <p key={index} className="antwort__text">
          {mitQuellenVerweisen(lesbar(absatz), springe)}
        </p>
      ))}

      {daten.erklaerung && <Erklaerung erklaerung={daten.erklaerung} />}
      {!daten.erklaerung && erklaerungGewuenscht && !demo && belegt && (
        <p className="hinweis hinweis--eng">
          Die gewünschte Erklärung konnte diesmal nicht erstellt werden. Die belegten Originalzitate sind unverändert.
        </p>
      )}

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
        <details className="quellen quellen--antwort" aria-label="Quellen" open={daten.quellen.length === 1 || quellenOffen} onToggle={(e) => setQuellenOffen(e.currentTarget.open)}>
          <summary>{daten.quellen.length === 1 ? '1 Quelle' : `${daten.quellen.length} Quellen`}</summary>
          <ul className="trefferliste">
            {daten.quellen.map((quelle) => (
              <QuellenKarte key={quelle.id} quelle={quelle} aussagen={daten.aussagen} />
            ))}
          </ul>
        </details>
      )}

      {istPraesentation() && !demo && !aufgezeichnet && daten.modus && <Ablauf daten={daten} />}

      <p className="hinweis">
        {daten.hinweis}
        {daten.modell && !aufgezeichnet && <> Modell: {daten.modell}.</>}
      </p>
    </article>
  )
}

// Freie KI-Paraphrase: getrennt vom belegten Text, mit Kennzeichnung, nie als Zitat. lang= hilft Screenreadern.
function Erklaerung({ erklaerung }) {
  const name = SPRACHEN.find((s) => s.code === erklaerung.sprache)?.name ?? erklaerung.sprache
  return (
    <section className="erklaerung" aria-label="KI-Erklärung">
      <p className="antwort__status">
        <span className="abzeichen">KI-Erklärung, kein Zitat</span>
        <span className="abzeichen">
          {name}
          {erklaerung.leichteSprache ? ', einfache Sprache' : ''}
        </span>
      </p>
      <p className="antwort__text" lang={erklaerung.sprache}>
        {erklaerung.text}
      </p>
      <p className="hinweis hinweis--eng">{erklaerung.hinweis}</p>
    </section>
  )
}

// Nur im Präsentationsmodus: was das Backend getan hat (Agent-Ablauf, Modellaufrufe).
function Ablauf({ daten }) {
  return (
    <p className="hinweis hinweis--eng">
      Ablauf ({daten.modus}):{' '}
      {daten.ablauf.length === 0
        ? 'keine Werkzeugaufrufe'
        : daten.ablauf.map((s) => `${s.werkzeug ?? 'unbekannt'} (${s.status}, ${s.trefferzahl} Treffer)`).join(' → ')}
      {daten.modellAufrufe !== null && ` · ${daten.modellAufrufe} Modellaufrufe`}
      {daten.abbruch && ` · Abbruch: ${daten.abbruch}`}
    </p>
  )
}

// Aus „… [Q1] …“ wird Text + Knopf „Quelle 1“, der die Quellenkarte mit derselben ID öffnet.
function mitQuellenVerweisen(text, springe) {
  return text.split(/(\[Q\d+\])/).map((teil, index) => {
    const treffer = teil.match(/^\[(Q\d+)\]$/)
    return treffer ? (
      <button key={index} type="button" className="verweis verweis--knopf" onClick={() => springe(treffer[1])}>
        Quelle {treffer[1].slice(1)}
      </button>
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
        <span className="verweis verweis--kennung">Quelle {quelle.id.replace(/^Q/, '')}</span> {quelle.titel}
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
