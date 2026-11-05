import BackendStatus from './components/BackendStatus.jsx'
import SearchPanel from './components/SearchPanel.jsx'

// Schritt 3: Suche mit Quellenangaben. Der Backend-Status steht unten als Hinweis.
export default function App() {
  return (
    <main className="seite">
      <h1>SV-Lotse</h1>
      <p>Finde Leistungen und Unterlagen der Sozialversicherung, immer mit Quellenangabe.</p>
      <SearchPanel />
      <BackendStatus />
    </main>
  )
}
