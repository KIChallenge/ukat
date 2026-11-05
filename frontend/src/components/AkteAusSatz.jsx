import { useState } from 'react'
import { SUCHE_MAX_BYTES, beschreibeFehler, ladeFormular, ladeLeistung, sucheLeistungen, utf8Bytes } from '../api.js'
import { leistungAlsFundstelle } from '../api/normalisieren.js'
import { pruefeGrenze } from '../grenze.js'
import { lesbar } from '../text.js'
import { istAufgezeichnet } from '../replay/lotse.js'
import GrenzeKarte from './GrenzeKarte.jsx'
import MehrLesen from './MehrLesen.jsx'
import MerkenKnopf from './MerkenKnopf.jsx'
import { AufgezeichnetChip } from './ModusChip.jsx'

// „Akte aus einem Satz“: Ein Alltagssatz führt über eine feste Abfolge öffentlicher Werkzeuge zu Leistung, zuständiger
// Stelle, Antrag und Rechtsgrundlage. Kein KI-Modell, nur Suche und Nachschlagen. Alles wird als Text gerendert.
// Beispiele tragen einen Skriptschritt: Er wählt die Aufzeichnung (Standard) oder live (Taste L). Freier Text läuft live.
const BEISPIELE = [
  { text: 'Meine Mutter braucht Hilfe im Alltag', skript: 'satz-alltag' },
  { text: 'Meine Mutter wurde aus dem Spital entlassen', skript: 'satz-spital' },
]

export default function AkteAusSatz() {
  const [eingabe, setEingabe] = useState('')
  const [fehlerEingabe, setFehlerEingabe] = useState('')
  const [state, setState] = useState({ status: 'idle' })

  async function starten(text, skript) {
    if (state.status === 'laedt') return
    const satz = text.trim()
    if (satz.length < 2) return setFehlerEingabe('Bitte mindestens 2 Zeichen eingeben.')
    if (utf8Bytes(satz) > SUCHE_MAX_BYTES) return setFehlerEingabe('Der Satz ist zu lang. Bitte kürzen Sie ihn.')
    setFehlerEingabe('')
    const grenze = pruefeGrenze(satz)
    if (grenze) return setState({ status: 'grenze', satz, grenze })

    setState({ status: 'laedt', satz, schritt: 'Suche läuft …' })
    try {
      const suche = await sucheLeistungen(satz, { schritt: skript })
      if (suche.leistungen.length === 0) {
        return setState({ status: 'leer', satz, nichtDurchsuchbar: suche.nichtDurchsuchbar })
      }
      await waehle(satz, suche, suche.leistungen[0].id, skript)
    } catch (error) {
      setState({ status: 'fehler', satz, message: beschreibeFehler(error) })
    }
  }

  async function waehle(satz, suche, id, skript) {
    setState({ status: 'laedt', satz, schritt: 'Leistung wird nachgeschlagen …' })
    try {
      const leistung = await ladeLeistung(id, { schritt: skript })
      let formular = null
      let formularFehler = null
      if (leistung.formulare.length > 0) {
        setState({ status: 'laedt', satz, schritt: 'Antrag wird nachgeschlagen …' })
        try {
          formular = await ladeFormular(leistung.formulare[0], { schritt: skript })
        } catch (error) {
          formularFehler = beschreibeFehler(error)
        }
      }
      const aufgezeichnet = !!(suche.aufgezeichnet || leistung.aufgezeichnet || formular?.aufgezeichnet)
      setState({ status: 'ok', satz, suche, leistung, formular, formularFehler, skript, aufgezeichnet })
    } catch (error) {
      setState({ status: 'fehler', satz, message: beschreibeFehler(error), erneut: () => waehle(satz, suche, id, skript) })
    }
  }

  const laedt = state.status === 'laedt'

  return (
    <section aria-labelledby="akte-titel">
      <h2 id="akte-titel">Akte aus einem Satz</h2>
      <p className="lead">Beschreiben Sie Ihre Situation in einem Satz. Wir suchen die passende Leistung, die zuständige Stelle und den Antrag.</p>

      <form
        className="suche"
        onSubmit={(event) => {
          event.preventDefault()
          starten(eingabe)
        }}
      >
        <label htmlFor="satz">Ihr Satz</label>
        <div className="suche__zeile">
          <input
            id="satz"
            type="text"
            value={eingabe}
            onChange={(event) => setEingabe(event.target.value)}
            placeholder="z. B. Meine Mutter braucht Hilfe im Alltag"
            autoComplete="off"
            aria-invalid={fehlerEingabe ? 'true' : 'false'}
          />
          <button type="submit" disabled={laedt}>
            {laedt ? 'Bitte warten …' : 'Akte anlegen'}
          </button>
        </div>
        {fehlerEingabe && (
          <p className="suche__fehler" role="alert">
            {fehlerEingabe}
          </p>
        )}
      </form>

      <p className="beispiele">
        Beispiele:{' '}
        {BEISPIELE.map((beispiel) => (
          <button
            key={beispiel.text}
            type="button"
            className="beispiele__knopf"
            disabled={laedt}
            onClick={() => {
              setEingabe(beispiel.text)
              starten(beispiel.text, beispiel.skript)
            }}
          >
            {beispiel.text}
          </button>
        ))}
      </p>

      <div className="ergebnisse" aria-live="polite">
        {state.status === 'laedt' && <p className="meldung">{state.schritt}</p>}
        {state.status === 'grenze' && <GrenzeKarte grenze={state.grenze} frage={state.satz} />}
        {state.status === 'leer' && (
          <p className="meldung">
            {state.nichtDurchsuchbar
              ? 'Keine Leistung gefunden, einige Quellen sind derzeit nicht durchsuchbar.'
              : 'Keine passende Leistung gefunden. Versuchen Sie es mit anderen Worten.'}
          </p>
        )}
        {state.status === 'fehler' && (
          <div className="meldung meldung--fehler">
            <p>{state.message}</p>
            <button type="button" onClick={state.erneut ?? (() => starten(state.satz))}>
              Erneut versuchen
            </button>
          </div>
        )}
        {state.status === 'ok' && <Akte daten={state} onWahl={(id) => waehle(state.satz, state.suche, id, state.skript)} />}
      </div>
    </section>
  )
}

function Akte({ daten, onWahl }) {
  const { leistung, formular, formularFehler, suche, satz } = daten
  // Bei einer Aufzeichnung nur Leistungen anbieten, zu denen es auch eine Aufzeichnung gibt
  const weitere = suche.leistungen.filter(
    (eintrag) => eintrag.id !== leistung.id && (!daten.aufgezeichnet || istAufgezeichnet(daten.skript, `leistung:${eintrag.id}`)),
  )

  return (
    <article className="akte" aria-label={`Akte: ${leistung.name}`}>
      {daten.aufgezeichnet && (
        <p>
          <AufgezeichnetChip hinweis="Echte Antworten der öffentlichen Werkzeuge vom 5. November 2026" />
        </p>
      )}
      <p className="hinweis hinweis--eng">
        Ablauf: Suche → Leistung nachschlagen{formular || formularFehler ? ' → Antrag nachschlagen' : ''}. Das ist eine feste
        Abfolge öffentlicher Quellen, kein KI-Modell. Ihr Satz: „{satz}“
      </p>
      {suche.nurStichwoerter && <p className="hinweis hinweis--eng">Eingeschränkte Suche: nur Stichwörter</p>}

      {weitere.length > 0 && (
        <p className="akte__wahl">
          Gefundene Leistungen:{' '}
          <span className="abzeichen">{leistung.name}</span>{' '}
          {weitere.map((eintrag) => (
            <button key={eintrag.id} type="button" className="beispiele__knopf" onClick={() => onWahl(eintrag.id)}>
              {eintrag.titel}
            </button>
          ))}
        </p>
      )}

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
        {leistung.zustaendig.length === 0 ? (
          <p>In den Quellen ist keine zuständige Stelle genannt.</p>
        ) : (
          <ul>
            {leistung.zustaendig.map((regel) => (
              <li key={regel.stelle}>
                <strong>{regel.stelle}</strong>: {regel.wann}
              </li>
            ))}
          </ul>
        )}
      </section>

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

      {(formular || formularFehler) && (
        <section className="akte__karte" aria-label="Antrag">
          <h3>4 Der Antrag</h3>
          {formularFehler && <p className="meldung meldung--fehler">{formularFehler}</p>}
          {formular && (
            <>
              <p>
                <strong>{formular.titel}</strong>
              </p>
              {formular.zweck && <p>{formular.zweck}</p>}
              <ul>
                {formular.stelle && <li>Empfänger: {formular.stelle}</li>}
                {formular.kanaele.length > 0 && <li>Einreichen: {formular.kanaele.join(', ')}</li>}
                {formular.adresse && <li>Adresse: {formular.adresse}</li>}
                {formular.anlagen.map((anlage) => (
                  <li key={anlage}>Beizulegen: {anlage}</li>
                ))}
              </ul>
              {formular.abschnitte.length > 0 && (
                <p className="hinweis hinweis--eng">
                  Der Antrag hat {formular.abschnitte.length} Abschnitte:{' '}
                  {formular.abschnitte.map((abschnitt) => `${abschnitt.titel} (${abschnitt.anzahl})`).join(', ')}.
                </p>
              )}
              <p className="hinweis hinweis--eng">Hier ist nur der Antrag beschrieben. Ausgefüllt und eingereicht wird er von Ihnen.</p>
            </>
          )}
        </section>
      )}

      {leistung.rechtsgrundlage.length > 0 && (
        <section className="akte__karte" aria-label="Rechtsgrundlage">
          <h3>5 Rechtsgrundlage</h3>
          <ul className="trefferliste">
            {leistung.rechtsgrundlage.slice(0, 4).map((ref) => (
              <li key={ref.zitat} className="treffer">
                <h4 className="treffer__titel">{ref.zitat}</h4>
                {ref.lesen ? (
                  <MehrLesen
                    fundstelle={{ titel: ref.zitat, auszug: '', zitat: ref.zitat, lesen: ref.lesen, vollstaendig: false }}
                  />
                ) : (
                  <p className="hinweis hinweis--eng">Kein Lesezeichen in den Quellen.</p>
                )}
                <p className="treffer__quelle">Quelle: {ref.zitat}</p>
              </li>
            ))}
          </ul>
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

      <p className="hinweis">
        Das ist keine Anspruchsprüfung. Ob Sie die Leistung bekommen, entscheidet die zuständige Stelle.
        {leistung.stand && ` Stand der Leistungsbeschreibung: ${leistung.stand}.`}
      </p>
    </article>
  )
}
