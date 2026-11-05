import { leistungAlsFundstelle } from '../api/normalisieren.js'
import { RUECKFRAGEN, gewaehlteStelle } from '../gespraech/skript.js'
import { lesbar } from '../text.js'
import MerkenKnopf from './MerkenKnopf.jsx'
import { AufgezeichnetChip } from './ModusChip.jsx'

// Erster Satz einer Beschreibung (wörtlich aus der Quelle, nur gekürzt)
export function ersterSatz(text, max = 280) {
  const klar = lesbar(text ?? '')
  const satz = klar.split(/(?<=[.!?])\s/)[0] ?? ''
  return satz.length <= max ? satz : `${satz.slice(0, max).replace(/\s\S*$/, '')} …`
}

export const AngabeTag = () => <span className="angabe-tag">Ihre Angabe</span>

// Die Akte rechts: baut sich aus dem Gespräch auf. Ohne Akte zeigt sie, was noch unbekannt ist (grau, gestrichelt).
export default function AkteAnsicht({ akte }) {
  if (!akte) return <LeereAkte />

  const leistung = akte.leistungen[akte.hauptId]
  const gewaehlt = gewaehlteStelle(akte)
  const zustaendig = [...leistung.zustaendig].sort((a, b) => Number(b.code === gewaehlt) - Number(a.code === gewaehlt))
  const wegeIds = akte.wege.filter((id) => id !== akte.hauptId)
  const andereTreffer = akte.treffer.filter((t) => t.id !== akte.hauptId && !akte.wege.includes(t.id))
  const angaben = (RUECKFRAGEN[akte.skript] ?? []).filter((f) => akte.angaben[f.id])
  const formular = akte.formular

  return (
    <article className="akte" aria-label={`Akte: ${leistung.name}`}>
      <h2 className="akte__titel">
        Ihre Akte: {leistung.name} {akte.aufgezeichnet && <AufgezeichnetChip hinweis="Echte Antworten der öffentlichen Werkzeuge vom 5. November 2026" />}
      </h2>
      <p className="hinweis hinweis--eng">
        Aufgebaut aus Ihrem Satz „{akte.satz}“ über eine feste Abfolge öffentlicher Quellen, ohne KI-Modell. Das ist keine
        Anspruchsprüfung.
      </p>
      {akte.nurStichwoerter && <p className="hinweis hinweis--eng">Eingeschränkte Suche: nur Stichwörter</p>}

      <section className="akte__karte" aria-label="Leistung">
        <h3>1 Leistung: {leistung.name}</h3>
        <p>{lesbar(leistung.zusammenfassung)}</p>
        {leistung.bedingungen.length > 0 && (
          <>
            <h4>Wichtige Voraussetzungen</h4>
            <ul>
              {leistung.bedingungen.map((bedingung) => (
                <li key={bedingung.text}>
                  {bedingung.text}
                  {bedingung.zitat && <span className="akte__quelle"> ({bedingung.zitat})</span>}
                </li>
              ))}
            </ul>
          </>
        )}
        <MerkenKnopf fundstelle={leistungAlsFundstelle(leistung)} />
      </section>

      <section className="akte__karte" aria-label="Zuständige Stelle">
        <h3>2 Wer ist zuständig?</h3>
        {zustaendig.length === 0 ? (
          <p>In den Quellen ist keine zuständige Stelle genannt.</p>
        ) : (
          <ul className="stellen">
            {zustaendig.map((regel) => {
              const markiert = regel.code === gewaehlt
              return (
                <li key={regel.code || regel.stelle} className={markiert ? 'stelle stelle--markiert' : gewaehlt ? 'stelle stelle--gedimmt' : 'stelle'}>
                  <strong>{regel.stelle}</strong> {markiert && <AngabeTag />}
                  <br />
                  {regel.wann}
                </li>
              )
            })}
          </ul>
        )}
      </section>

      {angaben.length > 0 && (
        <section className="akte__karte" aria-label="Ihre Angaben">
          <h3>Ihre Angaben</h3>
          <ul>
            {angaben.map((frage) => (
              <li key={frage.id}>
                {frage.text} <strong>{akte.angaben[frage.id].label}</strong> <AngabeTag />
              </li>
            ))}
          </ul>
        </section>
      )}

      {wegeIds.length > 0 && (
        <section className="akte__karte" aria-label="Weitere Leistungen">
          <h3>Weitere Leistungen zu Ihren Angaben</h3>
          <ul>
            {wegeIds.map((id) => {
              const details = akte.leistungen[id]
              const titel = details?.name ?? akte.treffer.find((t) => t.id === id)?.titel ?? id
              return (
                <li key={id}>
                  <strong>{titel}</strong> <AngabeTag />
                  <br />
                  {details ? ersterSatz(details.zusammenfassung) : 'Einzelheiten sind in der Aufzeichnung nicht enthalten.'}
                </li>
              )
            })}
          </ul>
        </section>
      )}

      <section className="akte__karte" aria-label="Nächste Schritte">
        <h3>3 So geht es weiter</h3>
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
      </section>

      {(formular || akte.formularFehler) && (
        <section className="akte__karte" aria-label="Antrag">
          <h3>4 Der Antrag (Beschreibung)</h3>
          {akte.formularFehler && <p className="meldung meldung--fehler">{akte.formularFehler}</p>}
          {formular && (
            <ul>
              <li>
                <strong>{formular.titel}</strong>
              </li>
              {formular.stelle && <li>Empfänger: {formular.stelle}</li>}
              {formular.kanaele.length > 0 && <li>Einreichen: {formular.kanaele.join(', ')}</li>}
              {formular.adresse && <li>Adresse: {formular.adresse}</li>}
            </ul>
          )}
          <p className="hinweis hinweis--eng">Ausgefüllt und eingereicht wird der Antrag von Ihnen.</p>
        </section>
      )}

      {leistung.unbekannt.length > 0 && (
        <section className="akte__karte akte__karte--offen" aria-label="Das wissen wir nicht">
          <h3>Das wissen wir nicht</h3>
          <ul>
            {leistung.unbekannt.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </section>
      )}

      {andereTreffer.length > 0 && (
        <details className="akte__treffer">
          <summary>Weitere Suchtreffer (nicht geprüft, nicht Teil der Akte)</summary>
          <ul>
            {andereTreffer.map((t) => (
              <li key={t.id}>{t.titel}</li>
            ))}
          </ul>
        </details>
      )}
    </article>
  )
}

function LeereAkte() {
  const zeilen = ['Leistung', 'Zuständige Stelle', 'Antrag']
  return (
    <article className="akte" aria-label="Akte, noch leer">
      <h2 className="akte__titel">Ihre Akte</h2>
      <p>Hier entsteht Ihre Akte. Erzählen Sie links in einem Satz, was Sie brauchen, oder wählen Sie einen Vorschlag.</p>
      <ul className="akte-leer">
        {zeilen.map((zeile) => (
          <li key={zeile} className="akte__karte akte__karte--offen">
            {zeile}: <em>noch unbekannt</em>
          </li>
        ))}
      </ul>
    </article>
  )
}
