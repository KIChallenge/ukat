import BackendStatus from './BackendStatus.jsx'
import SearchPanel from './SearchPanel.jsx'

// Startseite nach der Anmeldung: Begrüßung, passende Beispielsuchen, Suche, Systemstatus.
export default function Dashboard({ person }) {
  const vorname = person.name.split(' ')[0]

  return (
    <>
      <h1>{person.id === 'gast' ? 'Willkommen' : `Hallo, ${vorname}`}</h1>
      <p className="lead">{person.begruessung}</p>
      {person.situation && (
        <p className="situation">
          <strong>Beispielsituation (Demo):</strong> {person.situation}
        </p>
      )}
      <SearchPanel beispiele={person.beispiele} />
      <BackendStatus />
    </>
  )
}
