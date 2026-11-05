import { useEffect, useState } from 'react'
import ChatApp from './components/ChatApp.jsx'
import LoginScreen from './components/LoginScreen.jsx'
import { sitzungVerwerfen } from './api/sitzung.js'
import { leseKonto, schreibeKonto } from './konto.js'
import { leseSpeicher, schreibeSpeicher } from './storage.js'

// Wer ist angemeldet (Demo-Anmeldung, nur im Browser), größere Schrift, Demo-Modus.
export default function App() {
  const [konto, setKonto] = useState(leseKonto)
  const [grosseSchrift, setGrosseSchrift] = useState(() => leseSpeicher('sv.gross') === '1')
  const [demo, setDemo] = useState(() => leseSpeicher('sv.demo') === '1')

  // Außerhalb von React (<html>) die CSS-Klasse setzen, die die Grundschrift vergrößert
  useEffect(() => {
    document.documentElement.classList.toggle('gross', grosseSchrift)
  }, [grosseSchrift])

  function anmelden(neuesKonto) {
    schreibeKonto(neuesKonto)
    setKonto(neuesKonto)
  }

  function abmelden() {
    // Die nächste Person in diesem Browser soll nicht mit dem Gesprächsgedächtnis der vorigen weiterreden
    sitzungVerwerfen().catch(() => {})
    schreibeKonto(null)
    setKonto(null)
  }

  function schriftUmschalten() {
    schreibeSpeicher('sv.gross', grosseSchrift ? '0' : '1')
    setGrosseSchrift(!grosseSchrift)
  }

  function demoAendern(an) {
    schreibeSpeicher('sv.demo', an ? '1' : '0')
    setDemo(an)
  }

  if (!konto) return <LoginScreen onAnmelden={anmelden} />

  // key: Beim Kontowechsel startet die Chat-Oberfläche neu und lädt die Unterhaltungen dieses Kontos.
  return (
    <ChatApp
      key={konto.id}
      konto={konto}
      onAbmelden={abmelden}
      grosseSchrift={grosseSchrift}
      onSchriftUmschalten={schriftUmschalten}
      demo={demo}
      onDemoChange={demoAendern}
    />
  )
}
