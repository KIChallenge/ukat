import { useEffect, useState } from 'react'
import { diagnoseRat, pruefeVerbindung } from './kanal.js'

// „Technische Details“ für den Begleiter-Modus: welcher Weg genutzt wird, ob Server und Mitschau-Verbindung
// erreichbar sind und ob die Adresse sicher ist. Startet erst beim Aufklappen (keine Netzlast im Normalfall).
const ARTEN = {
  internet: 'Über den Server (WebSocket, Ende-zu-Ende verschlüsselt)',
  geraet: 'Nur dieses Gerät (zweites Fenster, ohne Netz)',
  auto: 'Wird gewählt …',
}

const jaNein = (wert) => (wert === null ? 'wird geprüft …' : wert ? 'ja' : 'nein')

export default function Diagnose({ art = 'auto', status }) {
  const [offen, setOffen] = useState(false)
  const [ergebnis, setErgebnis] = useState(null)
  const [laeuft, setLaeuft] = useState(false)
  const [runde, setRunde] = useState(0)

  useEffect(() => {
    if (!offen) return
    let aktuell = true
    setLaeuft(true)
    setErgebnis(null)
    pruefeVerbindung()
      .then((e) => aktuell && setErgebnis(e))
      .finally(() => aktuell && setLaeuft(false))
    return () => {
      aktuell = false
    }
  }, [offen, runde])

  return (
    <details className="begleiter-diagnose rr-block" onToggle={(event) => setOffen(event.currentTarget.open)}>
      <summary>Technische Details</summary>
      <dl>
        <dt>Weg</dt>
        <dd>{ARTEN[art] ?? art}</dd>
        {status && (
          <>
            <dt>Zustand</dt>
            <dd>{status}</dd>
          </>
        )}
        <dt>Adresse</dt>
        <dd>{window.location.origin}</dd>
        <dt>Sichere Adresse (https)</dt>
        <dd>{jaNein(ergebnis ? ergebnis.sichereAdresse && ergebnis.verschluesselung : null)}</dd>
        <dt>Server erreichbar</dt>
        <dd>{jaNein(ergebnis ? ergebnis.server : null)}</dd>
        <dt>Mitschau-Verbindung (WebSocket)</dt>
        <dd>{jaNein(ergebnis ? ergebnis.weiterleitung : null)}</dd>
        <dt>WebRTC / ICE</dt>
        <dd>nicht verwendet (Weiterleitung über den eigenen Server)</dd>
      </dl>
      {ergebnis && (
        <p className="begleiter-diagnose__rat" role="status">
          {diagnoseRat(ergebnis)} <small>({ergebnis.dauerMs} ms)</small>
        </p>
      )}
      <button type="button" className="begleiter-taste" disabled={laeuft} onClick={() => setRunde((n) => n + 1)}>
        {laeuft ? 'Prüfe …' : 'Erneut prüfen'}
      </button>
    </details>
  )
}
