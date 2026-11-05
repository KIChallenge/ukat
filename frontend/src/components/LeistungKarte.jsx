import { belegFuerBedingung } from '../gespraech/wege.js'
import { ersterSatz, lesbar } from '../text.js'
import AngabeTag from './AngabeTag.jsx'
import { QuellenZeile } from './WegKarte.jsx'

// Leistungskarte in der Akte: Beschreibung, Voraussetzungen mit Belegen, nächste Schritte und – bei JEDER Leistung,
// auch wenn es kurz ist – der gestrichelte graue Block „Das wissen wir nicht“.
export default function LeistungKarte({ leistung, onBeleg, angabe = false, offen = true, hauptleistung = false, children }) {
  const inhalt = (
    <>
      <p>{lesbar(leistung.zusammenfassung)}</p>

      {leistung.bedingungen.length > 0 && (
        <>
          <h4>Wichtige Voraussetzungen</h4>
          <ul>
            {leistung.bedingungen.map((bedingung) => (
              <li key={bedingung.text}>{bedingung.text}</li>
            ))}
          </ul>
          <QuellenZeile
            belege={leistung.bedingungen.filter((b) => b.zitat).map((b) => belegFuerBedingung(leistung, b))}
            onBeleg={onBeleg}
          />
        </>
      )}

      {children}

      {(leistung.schritte.length > 0 || leistung.unterlagen.length > 0) && (
        <>
          <h4>So geht es weiter</h4>
          {leistung.schritte.length > 0 && (
            <ol>
              {leistung.schritte.map((schritt) => (
                <li key={schritt}>{schritt}</li>
              ))}
            </ol>
          )}
          {leistung.unterlagen.length > 0 && (
            <>
              <h4>Unterlagen</h4>
              <ul>
                {leistung.unterlagen.map((unterlage) => (
                  <li key={unterlage}>{unterlage}</li>
                ))}
              </ul>
            </>
          )}
        </>
      )}

      <div className="unbekannt" aria-label={`Das wissen wir nicht: ${leistung.name}`}>
        <h4>Das wissen wir nicht</h4>
        {leistung.unbekannt.length > 0 ? (
          <ul>
            {leistung.unbekannt.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        ) : (
          <p>
            Zu dieser Leistung sind in den Quellen keine offenen Punkte vermerkt. Das heißt nicht, dass alles geklärt ist: Die
            Entscheidung trifft die zuständige Stelle.
          </p>
        )}
      </div>
    </>
  )

  const kopf = (
    <>
      {hauptleistung ? 'Leistung: ' : ''}
      {leistung.name} {angabe && <AngabeTag />}
    </>
  )

  if (hauptleistung) {
    return (
      <section className="akte__karte" aria-label={`Leistung: ${leistung.name}`}>
        <h3>{kopf}</h3>
        {inhalt}
      </section>
    )
  }
  return (
    <details className="akte__karte" open={offen}>
      <summary>
        <strong>{kopf}</strong> <span className="klein">{ersterSatz(leistung.zusammenfassung, 90)}</span>
      </summary>
      {inhalt}
    </details>
  )
}
