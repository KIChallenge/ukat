import { GAST, PERSONAS } from '../personas.js'

// Demo-Anmeldung: Auswahl einer fiktiven Person (oder Gast). Es gibt weder Passwörter noch echte Konten.
export default function LoginScreen({ onAnmelden }) {
  return (
    <section aria-labelledby="login-titel">
      <h1 id="login-titel">Willkommen beim SV-Lotse</h1>
      <p className="lead">
        Demo-Anmeldung: Wählen Sie eine fiktive Person und sehen Sie, wie der Lotse zur Situation passende
        Unterlagen und Quellen findet. Es werden keine echten Daten verwendet.
      </p>

      <ul className="personen">
        {PERSONAS.map((person) => (
          <li key={person.id}>
            <button type="button" className="person" onClick={() => onAnmelden(person.id)}>
              <span className="person__avatar" aria-hidden="true">
                {person.avatar}
              </span>
              <span className="person__text">
                <strong>{person.name}</strong>
                <span className="person__kurz">{person.kurz}</span>
                <span className="person__situation">{person.situation}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>

      <p>
        <button type="button" onClick={() => onAnmelden(GAST.id)}>
          Ohne Anmeldung fortfahren
        </button>
      </p>
      <p className="hinweis">
        In einer echten Version erfolgt die Anmeldung über eine verifizierte digitale Identität, zum
        Beispiel ID Austria. Diese Demo-Anmeldung ist davon unabhängig.
      </p>
    </section>
  )
}
