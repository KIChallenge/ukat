import { useState } from 'react'
import { FallProvider, useFall } from '../FallKontext.jsx'
import { istPraesentation } from '../praesentation.js'
import { leseSpeicher, schreibeSpeicher } from '../storage.js'
import AkteAusSatz from './AkteAusSatz.jsx'
import AskPanel from './AskPanel.jsx'
import BackendStatus from './BackendStatus.jsx'
import BriefZuAntrag from './BriefZuAntrag.jsx'
import FallPanel from './FallPanel.jsx'
import SearchPanel from './SearchPanel.jsx'

// Startseite nach der Anmeldung. Der FallProvider stellt „Mein Fall“ allen Bereichen zur Verfügung;
// key={person.id} (in App) sorgt dafür, dass jede Person ihren eigenen Fall hat.
export default function Dashboard({ person }) {
  return (
    <FallProvider personId={person.id}>
      <DashboardInhalt person={person} />
    </FallProvider>
  )
}

// Begrüßung, Umschalter Fragen / Quellensuche / Mein Fall, Systemstatus.
// Alle Bereiche bleiben im Speicher (nur ausgeblendet), damit beim Wechsel nichts verloren geht.
function DashboardInhalt({ person }) {
  const praesentation = istPraesentation()
  const { fall } = useFall()
  const [modus, setModus] = useState('frage') // 'frage' | 'suche' | 'fall' | 'brief' | 'akte'
  const [demo, setDemo] = useState(() => leseSpeicher('sv.demo') === '1')
  const [suchStart, setSuchStart] = useState(null)
  const eintraege = fall.gemerkt.length + fall.schritte.length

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
      <h1 className="nicht-drucken">{person.id === 'gast' ? 'Willkommen' : 'Ihr Überblick'}</h1>
      <p className="lead nicht-drucken">{person.begruessung}</p>
      {person.situation && (
        <p className="situation nicht-drucken">
          <strong>Beispielsituation (Demo):</strong> {person.situation}
        </p>
      )}

      <div className="modus nicht-drucken" role="group" aria-label="Bereich wählen">
        <button type="button" aria-pressed={modus === 'frage'} onClick={() => setModus('frage')}>
          Frage stellen
        </button>
        <button type="button" aria-pressed={modus === 'suche'} onClick={() => setModus('suche')}>
          Quellen durchsuchen
        </button>
        <button type="button" aria-pressed={modus === 'akte'} onClick={() => setModus('akte')}>
          Akte aus einem Satz
        </button>
        {praesentation && (
          <button type="button" aria-pressed={modus === 'brief'} onClick={() => setModus('brief')}>
            Vom Brief zum Antrag
          </button>
        )}
        <button
          type="button"
          aria-pressed={modus === 'fall'}
          aria-label={`Mein Fall, ${eintraege} Einträge`}
          onClick={() => setModus('fall')}
        >
          Mein Fall{eintraege > 0 && <span className="zaehler">{eintraege}</span>}
        </button>
      </div>

      <div hidden={modus !== 'frage'}>
        <AskPanel
          beispiele={person.fragen}
          demo={demo}
          zeigeDemoSchalter={praesentation}
          onDemoChange={demoAendern}
          onQuellenSuche={inQuellenSuchen}
        />
      </div>
      <div hidden={modus !== 'suche'}>
        <SearchPanel beispiele={person.beispiele} startAnfrage={suchStart} />
      </div>
      <div hidden={modus !== 'akte'}>
        <AkteAusSatz />
      </div>
      {praesentation && (
        <div hidden={modus !== 'brief'}>
          <BriefZuAntrag />
        </div>
      )}
      <div hidden={modus !== 'fall'}>
        <FallPanel person={person} />
      </div>

      {praesentation && <BackendStatus />}
    </>
  )
}
