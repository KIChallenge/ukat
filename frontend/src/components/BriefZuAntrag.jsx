import { useState } from 'react'
import daten from '../mock/briefZuAntrag.json'

// PROTOTYP „Brief wird Antrag“ in drei Schritten:
//  1 Brief lesen, 2 Medizin ausblenden (nur ausdrücklich Geschriebenes bleibt hell), 3 Antrag füllen mit Beleg je Feld.
// Die Daten sind erfunden (mock/briefZuAntrag.json). Alles wird als Text gerendert. Das Formular ist nur ein Entwurf.
const HERKUNFT = { document: 'aus dem Brief', user_stated: 'von Ihnen angegeben', profile: 'aus Ihrem Profil', derived: 'abgeleitet, bitte bestätigen' }

export default function BriefZuAntrag() {
  const [schritt, setSchritt] = useState(1) // 1 | 2 | 3
  const [gewaehlt, setGewaehlt] = useState(null) // Feld-ID

  const feld = daten.formular.felder.find((f) => f.id === gewaehlt)

  function absatzKlasse(absatz) {
    const klassen = ['brief__absatz']
    if (schritt >= 2) klassen.push(absatz.art === 'verwendet' ? 'brief__absatz--hell' : 'brief__absatz--grau')
    if (feld && feld.beleg === absatz.id) klassen.push('brief__absatz--beleg')
    return klassen.join(' ')
  }

  return (
    <section aria-labelledby="brief-titel">
      <h2 id="brief-titel">Vom Brief zum Antrag</h2>
      <p className="meldung brief__prototyp">
        <strong>Beispielablauf mit erfundenem Brief.</strong> Die Feldnamen stammen aus dem echten Antrag der Pensionsversicherung;
        die Werte sind erfunden und keine Aufzeichnung der echten Auswertung. Kein eingereichter Antrag.
      </p>

      <div className="brief__schritte" role="group" aria-label="Schritt wählen">
        <button type="button" aria-pressed={schritt === 1} onClick={() => setSchritt(1)}>
          1 Brief lesen
        </button>
        <button type="button" aria-pressed={schritt === 2} onClick={() => setSchritt(2)}>
          2 Medizin ausblenden
        </button>
        <button type="button" aria-pressed={schritt === 3} onClick={() => setSchritt(3)}>
          3 Antrag füllen
        </button>
      </div>

      <div className="brief__raster">
        <article className="brief" aria-label={daten.brief.titel}>
          <h3>{daten.brief.titel}</h3>
          {daten.brief.absaetze.map((absatz) => (
            <p key={absatz.id} className={absatzKlasse(absatz)}>
              <span className="brief__seite">S. {absatz.seite}</span> {absatz.text}
              {schritt >= 2 && absatz.art === 'medizin' && (
                <span className="brief__marke"> · nicht verwendet</span>
              )}
            </p>
          ))}
          {schritt === 1 && <p className="hinweis hinweis--eng">Gleich sehen Sie, was SV-Lotse aus diesem Brief verwendet.</p>}
        </article>

        {schritt === 3 && (
          <article className="formular" aria-label={daten.formular.titel}>
            <h3>{daten.formular.titel}</h3>
            <p className="abzeichen abzeichen--grenze">Entwurf, nicht eingereicht</p>
            <ul className="formular__liste">
              {daten.formular.felder.map((f) => (
                <li key={f.id}>
                  <button
                    type="button"
                    className={`formular__feld formular__feld--${f.herkunft === 'derived' ? 'pruefen' : 'belegt'}`}
                    aria-pressed={gewaehlt === f.id}
                    onClick={() => setGewaehlt(gewaehlt === f.id ? null : f.id)}
                  >
                    <span className="formular__label">{f.label}</span>
                    <span className="formular__wert">{f.wert}</span>
                    <span className="formular__herkunft">{HERKUNFT[f.herkunft]} · Beleg anzeigen</span>
                  </button>
                </li>
              ))}
              {daten.formular.abgelehnt.map((a) => (
                <li key={a.label} className="formular__abgelehnt">
                  <span className="formular__label">{a.label}</span>
                  <span className="formular__herkunft">{a.grund}</span>
                </li>
              ))}
              {daten.formular.offen.map((o) => (
                <li key={o.label} className="formular__offen">
                  <span className="formular__label">{o.label}: noch offen</span>
                  <span className="formular__herkunft">{o.frage}</span>
                </li>
              ))}
            </ul>

            <div aria-live="polite">
              {feld && (
                <p className="formular__beleg">
                  <strong>Beleg im Brief, Seite {daten.brief.absaetze.find((a) => a.id === feld.beleg)?.seite}:</strong> „
                  {feld.zitat}“
                </p>
              )}
            </div>
          </article>
        )}
      </div>

      <p className="hinweis">
        SV-Lotse übernimmt nur ausdrücklich Geschriebenes und keine Diagnosen. Ein Entwurf ist kein Antrag: Prüfen,
        unterschreiben und einreichen müssen Sie selbst.
      </p>
    </section>
  )
}
