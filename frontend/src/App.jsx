import { useEffect, useState } from 'react'
import Dashboard from './components/Dashboard.jsx'
import Header from './components/Header.jsx'
import { LENA } from './personas.js'
import { leseSpeicher, schreibeSpeicher } from './storage.js'

// Seitenrahmen und Schalter für größere Schrift. Keine Anmeldung: Die Beispielperson ist fest (Lena Berger, fiktiv).
// Gemerkt wird nur die Schriftgröße; ohne Speicher geht sie beim Neuladen verloren.
export default function App() {
  const [grosseSchrift, setGrosseSchrift] = useState(() => leseSpeicher('sv.gross') === '1')

  // Außerhalb von React (<html>) die CSS-Klasse setzen, die die Grundschrift vergrößert
  useEffect(() => {
    document.documentElement.classList.toggle('gross', grosseSchrift)
  }, [grosseSchrift])

  function schriftUmschalten() {
    schreibeSpeicher('sv.gross', grosseSchrift ? '0' : '1')
    setGrosseSchrift(!grosseSchrift)
  }

  return (
    <>
      <a className="skip" href="#inhalt">
        Zum Inhalt springen
      </a>
      <Header person={LENA} grosseSchrift={grosseSchrift} onSchriftUmschalten={schriftUmschalten} />
      <main id="inhalt" className="seite">
        <Dashboard person={LENA} />
      </main>
    </>
  )
}
