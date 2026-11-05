import { useState } from 'react'

// Schritt 1: nur prüfen, dass React läuft. Der Zähler beweist, dass Zustand (useState) und Klicks funktionieren.
export default function App() {
  const [klicks, setKlicks] = useState(0)

  return (
    <main className="seite">
      <h1>SV-Lotse</h1>
      <p>Das Frontend läuft. React und Vite sind eingerichtet.</p>
      <button onClick={() => setKlicks(klicks + 1)}>Klicks: {klicks}</button>
    </main>
  )
}
