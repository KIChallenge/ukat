import { useId, useState } from 'react'
import { useFall } from '../FallKontext.jsx'
import { ERINNERUNG_SCHRITT, NOTIZEN, baueIcs, googleLink, heuteText, pruefeDatum, standardDatum } from '../erinnerung.js'
import Icon from './Icon.jsx'

// Karte „Erinnerung“: Datum wählen, eine von drei neutralen Notizen, dann .ics-Datei oder Google-Kalender-Link.
// Das ist eine Erinnerung, keine Terminbuchung. Nach dem Speichern oder Öffnen des Links gilt der Schritt in „Mein Fall“
// und in der Routenlinie als erledigt. Der Titel ist immer allgemein (kein Name, keine Leistung, keine Gesundheitsangabe).
export default function ErinnerungKarte() {
  const { fall, schrittErledigt } = useFall()
  const gruppe = useId()
  const [datum, setDatum] = useState(() => standardDatum())
  const [notizId, setNotizId] = useState(NOTIZEN[0].id)
  const gueltig = pruefeDatum(datum)
  const erledigt = fall.schritte.some((s) => s.text === ERINNERUNG_SCHRITT && s.erledigt)

  function speichere() {
    if (!gueltig) return
    const blob = new Blob([baueIcs({ datum, notizId })], { type: 'text/calendar;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'sv-lotse-erinnerung.ics'
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
    schrittErledigt(ERINNERUNG_SCHRITT)
  }

  return (
    <section className="erinnerung" aria-label="Erinnerung">
      <h3 className="erinnerung__titel">
        <Icon name="calendar" size={22} /> Erinnerung
      </h3>
      <p className="erinnerung__label">Erinnerung, keine Terminbuchung</p>

      <div className="erinnerung__gruppe">
        <label htmlFor={`${gruppe}-datum`}>Wann soll Sie der Kalender erinnern?</label>
        <input id={`${gruppe}-datum`} type="date" value={datum} min={heuteText()} onChange={(e) => setDatum(e.target.value)} aria-invalid={gueltig ? 'false' : 'true'} />
        {!gueltig && <p className="suche__fehler">Bitte wählen Sie ein Datum ab heute.</p>}
      </div>

      <fieldset className="erinnerung__gruppe">
        <legend>Woran soll erinnert werden?</legend>
        {NOTIZEN.map((n) => (
          <label key={n.id} className={`stufe${notizId === n.id ? ' stufe--an' : ''}`}>
            <input type="radio" name={`${gruppe}-notiz`} checked={notizId === n.id} onChange={() => setNotizId(n.id)} />
            {n.text}
          </label>
        ))}
      </fieldset>

      <div className="erinnerung__aktionen">
        <button type="button" className="knopf--haupt" disabled={!gueltig} onClick={speichere}>
          Als Datei speichern (.ics)
        </button>
        <a
          className={`knopf-link${gueltig ? '' : ' knopf-link--aus'}`}
          href={gueltig ? googleLink({ datum, notizId }) : undefined}
          aria-disabled={gueltig ? undefined : 'true'}
          target="_blank"
          rel="noopener noreferrer"
          onClick={() => gueltig && schrittErledigt(ERINNERUNG_SCHRITT)}
        >
          In Google Kalender öffnen
        </a>
      </div>
      <p className="klein">Wenn Sie den Link öffnen, geht der allgemeine Titel an Google. Die Datei bleibt auf Ihrem Gerät.</p>
      {erledigt && (
        <p className="erinnerung__fertig" role="status">
          <Icon name="check" size={18} /> Erledigt: in „Mein Fall“ abgehakt.
        </p>
      )}
    </section>
  )
}
