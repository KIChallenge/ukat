import { AufgezeichnetChip } from './ModusChip.jsx'
import { lesbar } from '../text.js'

// Anzeige während eine Antwort eintrifft: Statuszeilen, schon geprüfte Originalzitate und – GETRENNT davon – die
// vorläufige KI-Erklärung. Alles Vorläufige verschwindet, sobald das Ergebnis da ist oder etwas schiefgeht.
export default function StromAnzeige({ zustand, aufgezeichnet, onStopp }) {
  const quellen = zustand.quellenVorlaeufig?.quellen ?? []
  return (
    <div className="strom" aria-label="Antwort wird erstellt">
      <p className="antwort__status">
        {aufgezeichnet && <AufgezeichnetChip hinweis="Inhalt aus einer echten Antwort, Zeitablauf nachgestellt" />}
      </p>
      <p className="meldung" role="status">
        {zustand.statusText || 'Verbindung wird aufgebaut …'}
      </p>
      {quellen.length > 0 && (
        <section aria-label="Geprüfte Originalquellen">
          <h3 className="antwort__quellen-titel">Geprüfte Originalquellen</h3>
          <ul className="trefferliste">
            {quellen.map((quelle) => (
              <li key={quelle.id} className="treffer">
                <h4 className="treffer__titel">
                  <span className="verweis verweis--kennung">{quelle.id}</span> {quelle.titel}
                </h4>
                <p className="treffer__auszug">{lesbar(quelle.auszug)}</p>
                <p className="treffer__quelle">Quelle: {quelle.zitat}</p>
              </li>
            ))}
          </ul>
        </section>
      )}
      {zustand.erklaerungTeil && (
        <section className="erklaerung" aria-label="KI-Erklärung, vorläufig">
          <p className="antwort__status">
            <span className="abzeichen">KI-Erklärung, kein Zitat (wird erstellt)</span>
          </p>
          <p className="antwort__text">{zustand.erklaerungTeil}</p>
          {zustand.hinweis && <p className="hinweis hinweis--eng">{zustand.hinweis}</p>}
        </section>
      )}
      <p>
        <button type="button" className="knopf--leise" onClick={onStopp}>
          Stopp
        </button>
      </p>
    </div>
  )
}
