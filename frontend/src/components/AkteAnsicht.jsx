import { leistungAlsFundstelle } from '../api/normalisieren.js'
import { RUECKFRAGEN, gewaehlteStelle } from '../gespraech/skript.js'
import AngabeTag from './AngabeTag.jsx'
import LeistungKarte from './LeistungKarte.jsx'
import MerkenKnopf from './MerkenKnopf.jsx'
import { AufgezeichnetChip } from './ModusChip.jsx'

// Die Akte rechts: baut sich aus dem Gespräch auf. Ohne Akte zeigt sie, was noch unbekannt ist (grau, gestrichelt).
export default function AkteAnsicht({ akte, onBeleg }) {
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
        Das habe ich aus Ihrem Satz „{akte.satz}“ in öffentlichen Quellen gefunden, ohne künstliche Intelligenz. Das ist keine
        Anspruchsprüfung. Auf die Quellen können Sie tippen.
      </p>
      {akte.nurStichwoerter && <p className="hinweis hinweis--eng">Eingeschränkte Suche: nur Stichwörter</p>}

      <LeistungKarte leistung={leistung} onBeleg={onBeleg} hauptleistung>
        <MerkenKnopf fundstelle={leistungAlsFundstelle(leistung)} />
      </LeistungKarte>

      <section className="akte__karte" aria-label="Zuständige Stelle">
        <h3>Wer ist zuständig?</h3>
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
        <section aria-label="Weitere Wege" className="akte__wege">
          <h3>Weitere Wege zu Ihren Angaben</h3>
          {wegeIds.map((id) => {
            const details = akte.leistungen[id]
            const titel = akte.treffer.find((t) => t.id === id)?.titel ?? id
            return details ? (
              <LeistungKarte key={id} leistung={details} onBeleg={onBeleg} angabe offen={false} />
            ) : (
              <section key={id} className="akte__karte akte__karte--offen">
                <strong>{titel}</strong> <AngabeTag />
                <br />
                Einzelheiten sind in der Aufzeichnung nicht enthalten.
              </section>
            )
          })}
        </section>
      )}

      {(formular || akte.formularFehler) && (
        <section className="akte__karte" aria-label="Antrag">
          <h3>Der Antrag (Beschreibung)</h3>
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
      <p>Hier entsteht Ihre Akte. Erzählen Sie im Gespräch in einem Satz, was Sie brauchen, oder wählen Sie einen Vorschlag.</p>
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
