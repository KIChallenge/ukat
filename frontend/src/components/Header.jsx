// Kopfzeile: Name der App, Schalter „Größere Schrift“ und (wenn angemeldet) die aktuelle Person.
export default function Header({ person, onAbmelden, grosseSchrift, onSchriftUmschalten }) {
  return (
    <header className="kopf">
      <div className="kopf__inhalt">
        <span className="kopf__marke">SV-Lotse</span>
        <div className="kopf__aktionen">
          {/* aria-pressed sagt Screenreadern, ob der Schalter gerade an ist */}
          <button
            type="button"
            className="knopf--leise"
            aria-pressed={grosseSchrift}
            onClick={onSchriftUmschalten}
          >
            Größere Schrift
          </button>
          {person && (
            <>
              <span className="kopf__person">
                <span aria-hidden="true">{person.avatar}</span> {person.name}
              </span>
              <button type="button" className="knopf--leise" onClick={onAbmelden}>
                Person wechseln
              </button>
            </>
          )}
        </div>
      </div>
    </header>
  )
}
