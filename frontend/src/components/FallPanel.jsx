import { useState } from 'react'
import { useFall } from '../FallKontext.jsx'
import { maxSchrittLaenge } from '../fall.js'
import { lesbar } from '../text.js'

// „Mein Fall“: eigene nächste Schritte (Checkliste), gemerkte Quellen und Druckansicht.
export default function FallPanel({ person }) {
  const { fall, vergessen, schrittHinzufuegen, schrittUmschalten, schrittEntfernen } = useFall()
  const [neuerSchritt, setNeuerSchritt] = useState('')

  const erledigt = fall.schritte.filter((schritt) => schritt.erledigt).length
  const vorhandene = new Set(fall.schritte.map((schritt) => schritt.text.toLowerCase()))
  const vorschlaege = (person.schritte ?? []).filter((text) => !vorhandene.has(text.toLowerCase()))

  function beiAbsenden(event) {
    event.preventDefault()
    if (schrittHinzufuegen(neuerSchritt)) setNeuerSchritt('')
  }

  return (
    <section id="fall" aria-labelledby="fall-titel">
      <h2 id="fall-titel">Mein Fall</h2>

      {/* Nur im Ausdruck sichtbar: wem gehört die Liste, von wann */}
      <p className="nur-druck">
        SV-Lotse · {person.id === 'gast' ? 'Gast' : person.name} · {new Date().toLocaleDateString('de-AT')} · Beispieldaten
        (Demo)
      </p>

      <h3>
        Nächste Schritte{' '}
        {fall.schritte.length > 0 && (
          <span className="klein">
            ({erledigt} von {fall.schritte.length} erledigt)
          </span>
        )}
      </h3>

      {fall.schritte.length === 0 ? (
        <p className="meldung">Noch keine Schritte. Fügen Sie einen hinzu oder wählen Sie einen Vorschlag.</p>
      ) : (
        <ul className="schritte">
          {fall.schritte.map((schritt) => (
            <li key={schritt.id} className={schritt.erledigt ? 'schritt schritt--erledigt' : 'schritt'}>
              <label>
                <input type="checkbox" checked={schritt.erledigt} onChange={() => schrittUmschalten(schritt.id)} />
                <span>{schritt.text}</span>
              </label>
              <button
                type="button"
                className="knopf--leise nicht-drucken"
                aria-label={`Schritt entfernen: ${schritt.text}`}
                onClick={() => schrittEntfernen(schritt.id)}
              >
                Entfernen
              </button>
            </li>
          ))}
        </ul>
      )}

      <form className="suche nicht-drucken" onSubmit={beiAbsenden}>
        <label htmlFor="neuer-schritt">Neuer Schritt</label>
        <div className="suche__zeile">
          <input
            id="neuer-schritt"
            type="text"
            value={neuerSchritt}
            onChange={(event) => setNeuerSchritt(event.target.value)}
            maxLength={maxSchrittLaenge}
            placeholder="z. B. Unterlagen zusammenstellen"
            autoComplete="off"
          />
          <button type="submit">Hinzufügen</button>
        </div>
      </form>

      {vorschlaege.length > 0 && (
        <p className="beispiele nicht-drucken">
          Vorschläge:{' '}
          {vorschlaege.map((text) => (
            <button key={text} type="button" className="beispiele__knopf" onClick={() => schrittHinzufuegen(text)}>
              + {text}
            </button>
          ))}
        </p>
      )}

      <h3>Gemerkte Quellen ({fall.gemerkt.length})</h3>
      {fall.gemerkt.length === 0 ? (
        <p className="meldung">
          Noch nichts gemerkt. Bei Antworten und Fundstellen gibt es den Knopf „Zu Mein Fall merken“.
        </p>
      ) : (
        <ul className="trefferliste">
          {fall.gemerkt.map((quelle) => (
            <li key={quelle.id} className="treffer">
              <h4 className="treffer__titel">{quelle.titel}</h4>
              <p className="treffer__auszug">{lesbar(quelle.auszug)}</p>
              <p
                className="treffer__quelle"
                title={quelle.pruefsumme ? `Prüfsumme (SHA-256): ${quelle.pruefsumme}` : undefined}
              >
                Quelle: {quelle.datei} · PDF-Seite {quelle.seite}
              </p>
              <button type="button" className="knopf--leise nicht-drucken" onClick={() => vergessen(quelle.id)}>
                Entfernen
              </button>
            </li>
          ))}
        </ul>
      )}

      <p className="hinweis">
        Fundstellen sind keine bestätigten Leistungsansprüche; die zuständige Stelle entscheidet verbindlich. Diese Liste
        liegt nur in diesem Browser und enthält nur, was hier eingetragen oder gemerkt wurde.
      </p>

      <p className="nicht-drucken">
        <button type="button" onClick={() => window.print()}>
          Drucken / als PDF speichern
        </button>
      </p>
    </section>
  )
}
