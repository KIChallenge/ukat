import { ArrowRight } from 'lucide-react'
import { useState } from 'react'
import { kontoAusEingabe, kontoAusPersona } from '../konto.js'
import { GAST, PERSONAS } from '../personas.js'
import { SvLogo } from './Markenzeichen.jsx'

// Demo-Anmeldung: beliebiger Name (E-Mail optional) oder eine fiktive Beispielperson. Kein Passwort, kein Serverkonto;
// alles bleibt in diesem Browser. Gleicher Name bzw. gleiche E-Mail = dieselben Unterhaltungen.
export default function LoginScreen({ onAnmelden }) {
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [fehler, setFehler] = useState('')

  function anmelden(event) {
    event.preventDefault()
    if (name.trim().length < 2) {
      setFehler('Bitte geben Sie einen Namen ein (mindestens 2 Zeichen).')
      return
    }
    onAnmelden(kontoAusEingabe(name, email))
  }

  return (
    <div className="login">
      <main className="login__karte" aria-labelledby="login-titel">
        <div className="login__marke">
          <SvLogo />
        </div>
        <h1 id="login-titel" className="login__titel">
          Willkommen beim SV-Lotsen
        </h1>
        <p className="login__text">
          Ihr persönlicher Lotse durch die Leistungen der österreichischen Sozialversicherung, mit Belegen aus
          offiziellen Unterlagen.
        </p>

        <form className="login__formular" onSubmit={anmelden} noValidate>
          <label htmlFor="login-name">Name</label>
          <input
            id="login-name"
            type="text"
            autoComplete="name"
            value={name}
            onChange={(event) => {
              setName(event.target.value)
              if (fehler) setFehler('')
            }}
            aria-invalid={fehler ? 'true' : 'false'}
            aria-describedby={fehler ? 'login-fehler' : undefined}
            placeholder="z. B. Maria Muster"
          />
          <label htmlFor="login-email">
            E-Mail <span className="login__optional">(optional)</span>
          </label>
          <input
            id="login-email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="name@beispiel.at"
          />
          {fehler && (
            <p id="login-fehler" className="login__fehler" role="alert">
              {fehler}
            </p>
          )}
          <button type="submit" className="knopf knopf--haupt knopf--breit">
            Anmelden
          </button>
        </form>

        <div className="login__trenner">
          <span>oder mit einer Beispielperson testen</span>
        </div>

        <ul className="personen">
          {PERSONAS.map((person) => (
            <li key={person.id}>
              <button type="button" className="person" onClick={() => onAnmelden(kontoAusPersona(person.id))}>
                <span className="person__avatar" aria-hidden="true">
                  {person.avatar}
                </span>
                <span className="person__text">
                  <strong>{person.name}</strong>
                  <span className="person__kurz">{person.kurz}</span>
                </span>
                <ArrowRight aria-hidden="true" className="person__pfeil" />
              </button>
            </li>
          ))}
        </ul>

        <button type="button" className="knopf knopf--text login__gast" onClick={() => onAnmelden(kontoAusPersona(GAST.id))}>
          Ohne Anmeldung fortfahren
        </button>
      </main>
    </div>
  )
}
