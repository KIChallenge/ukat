import { Component } from 'react'

// Letzte Stufe der Fehlerleiter: Stürzt ein Teil der Oberfläche ab, bleibt eine lesbare Seite statt eines leeren Fensters.
// Das Gespräch liegt im Speicher des Browsers und geht nicht verloren.
export default class FehlerGrenze extends Component {
  state = { fehler: false }

  static getDerivedStateFromError() {
    return { fehler: true }
  }

  render() {
    if (!this.state.fehler) return this.props.children
    return (
      <main className="seite fehlerseite" role="alert">
        <h1>Das hat nicht geklappt</h1>
        <p>Es ist ein Fehler aufgetreten. Ihr Gespräch ist auf diesem Gerät gespeichert und geht nicht verloren.</p>
        <button type="button" className="knopf--haupt" onClick={() => window.location.reload()}>
          Seite neu laden
        </button>
      </main>
    )
  }
}
