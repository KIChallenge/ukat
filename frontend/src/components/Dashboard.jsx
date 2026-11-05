import { useState } from 'react'
import { leseSpeicher, schreibeSpeicher } from '../storage.js'
import AskPanel from './AskPanel.jsx'
import BackendStatus from './BackendStatus.jsx'
import SearchPanel from './SearchPanel.jsx'

// Startseite nach der Anmeldung: Begrüßung, Umschalter Fragen/Quellensuche, Systemstatus.
// Beide Bereiche bleiben im Speicher (nur ausgeblendet), damit beim Wechsel nichts verloren geht.
export default function Dashboard({ person }) {
  const vorname = person.name.split(' ')[0]
  const [modus, setModus] = useState('frage') // 'frage' | 'suche'
  const [demo, setDemo] = useState(() => leseSpeicher('sv.demo') === '1')
  const [suchStart, setSuchStart] = useState(null)

  function demoAendern(an) {
    schreibeSpeicher('sv.demo', an ? '1' : '0')
    setDemo(an)
  }

  function inQuellenSuchen(text) {
    setSuchStart({ text, nummer: Date.now() })
    setModus('suche')
  }

  return (
    <>
      <h1>{person.id === 'gast' ? 'Willkommen' : `Hallo, ${vorname}`}</h1>
      <p className="lead">{person.begruessung}</p>
      {person.situation && (
        <p className="situation">
          <strong>Beispielsituation (Demo):</strong> {person.situation}
        </p>
      )}

      <div className="modus" role="group" aria-label="Bereich wählen">
        <button type="button" aria-pressed={modus === 'frage'} onClick={() => setModus('frage')}>
          Frage stellen
        </button>
        <button type="button" aria-pressed={modus === 'suche'} onClick={() => setModus('suche')}>
          Quellen durchsuchen
        </button>
      </div>

      <div hidden={modus !== 'frage'}>
        <AskPanel
          beispiele={person.fragen}
          demo={demo}
          onDemoChange={demoAendern}
          onQuellenSuche={inQuellenSuchen}
        />
      </div>
      <div hidden={modus !== 'suche'}>
        <SearchPanel beispiele={person.beispiele} startAnfrage={suchStart} />
      </div>

      <BackendStatus />
    </>
  )
}
