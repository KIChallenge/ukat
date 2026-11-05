import { useEffect, useState } from 'react'
import Dashboard from './components/Dashboard.jsx'
import Header from './components/Header.jsx'
import LoginScreen from './components/LoginScreen.jsx'
import { findePerson } from './personas.js'
import { leseSpeicher, schreibeSpeicher } from './storage.js'

// Schritt 4: Seitenrahmen, Demo-Anmeldung (nur im Browser) und Schalter für größere Schrift.
// Gemerkt wird nur die Personen-ID und die Schriftgröße; beides geht ohne Speicher einfach verloren.
export default function App() {
  const [personId, setPersonId] = useState(() => leseSpeicher('sv.person'))
  const [grosseSchrift, setGrosseSchrift] = useState(() => leseSpeicher('sv.gross') === '1')

  // Unbekannte oder veraltete ID im Speicher -> person ist null -> Anmeldeseite
  const person = personId ? findePerson(personId) : null

  // Außerhalb von React (<html>) die CSS-Klasse setzen, die die Grundschrift vergrößert
  useEffect(() => {
    document.documentElement.classList.toggle('gross', grosseSchrift)
  }, [grosseSchrift])

  function anmelden(id) {
    schreibeSpeicher('sv.person', id)
    setPersonId(id)
  }

  function abmelden() {
    schreibeSpeicher('sv.person', null)
    setPersonId(null)
  }

  function schriftUmschalten() {
    schreibeSpeicher('sv.gross', grosseSchrift ? '0' : '1')
    setGrosseSchrift(!grosseSchrift)
  }

  return (
    <>
      <a className="skip" href="#inhalt">
        Zum Inhalt springen
      </a>
      <Header
        person={person}
        onAbmelden={abmelden}
        grosseSchrift={grosseSchrift}
        onSchriftUmschalten={schriftUmschalten}
      />
      <main id="inhalt" className="seite">
        {/* key={person.id}: Beim Personenwechsel startet die Startseite komplett neu (leere Suche) */}
        {person ? <Dashboard key={person.id} person={person} /> : <LoginScreen onAnmelden={anmelden} />}
      </main>
    </>
  )
}
