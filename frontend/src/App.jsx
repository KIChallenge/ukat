import BackendStatus from './components/BackendStatus.jsx'

// Schritt 2: Seitenrahmen + Backend-Status. Die Suche folgt in Schritt 3.
export default function App() {
  return (
    <main className="seite">
      <h1>SV-Lotse</h1>
      <p>Finde Leistungen und Unterlagen der Sozialversicherung, immer mit Quellenangabe.</p>
      <BackendStatus />
    </main>
  )
}
