import ModusChip from './ModusChip.jsx'

// Kopfzeile: Name, Kennzeichnung als Prototyp (kein offizielles Angebot), Schriftgröße „A / A+“ und die Beispielperson.
// Es gibt keine Anmeldung: Der Prototyp zeigt eine fiktive Person (laut Schnittstellenvertrag kein Login).
export default function Header({ person, grosseSchrift, onSchriftUmschalten }) {
  const initialen = person.name
    .split(' ')
    .map((teil) => teil[0])
    .join('')
  return (
    <header className="kopf">
      <div className="kopf__inhalt">
        <div className="kopf__titel">
          <span className="kopf__marke">SV-Lotse</span>
          <span className="kopf__unter">Prototyp der KI Challenge 2026. Kein offizielles Angebot.</span>
        </div>
        <div className="kopf__aktionen">
          {/* aria-pressed sagt Screenreadern, welche Größe gerade gilt */}
          <ModusChip />
          <div className="schrift" role="group" aria-label="Schriftgröße">
            <button type="button" className="knopf--leise" aria-pressed={!grosseSchrift} onClick={() => grosseSchrift && onSchriftUmschalten()}>
              A
            </button>
            <button
              type="button"
              className="knopf--leise"
              aria-pressed={grosseSchrift}
              aria-label="Größere Schrift"
              onClick={() => !grosseSchrift && onSchriftUmschalten()}
            >
              A+
            </button>
          </div>
          <span className="kopf__person">
            <span className="initialen" aria-hidden="true">
              {initialen}
            </span>
            {person.name} <span className="klein">(fiktiv)</span>
          </span>
        </div>
      </div>
    </header>
  )
}
