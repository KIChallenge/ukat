import { useEffect, useState } from 'react'
import Dashboard from './components/Dashboard.jsx'
import { LENA } from './personas.js'
import { leseSpeicher, schreibeSpeicher } from './storage.js'

// Seitenrahmen und Schriftgröße (3 Stufen, einstellbar unter „Einstellungen“). Keine Anmeldung: Die Beispielperson ist
// fest (Lena Berger, erfunden). Gemerkt wird nur die Schriftgröße; ohne Speicher geht sie beim Neuladen verloren.
function ladeSchrift() {
  const stufe = Number(leseSpeicher('sv.schrift'))
  if (stufe === 0 || stufe === 1 || stufe === 2) return stufe
  return leseSpeicher('sv.gross') === '1' ? 1 : 0 // frühere Einstellung „A+“ übernehmen
}

export default function App() {
  const [schrift, setSchriftRoh] = useState(ladeSchrift)

  // Außerhalb von React (<html>) die CSS-Klasse setzen, die die Grundschrift vergrößert
  useEffect(() => {
    document.documentElement.classList.toggle('schrift-1', schrift === 1)
    document.documentElement.classList.toggle('schrift-2', schrift === 2)
  }, [schrift])

  function setSchrift(stufe) {
    schreibeSpeicher('sv.schrift', String(stufe))
    setSchriftRoh(stufe)
  }

  return <Dashboard person={LENA} schrift={schrift} onSchrift={setSchrift} />
}
