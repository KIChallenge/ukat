import { useEffect, useState } from 'react'
import { beschreibeFehler, getHealth } from '../api.js'

// Zeigt, ob das Backend erreichbar ist und ob die Wissensbasis importiert wurde.
// Drei Zustände: loading (Anfrage läuft), ok (Antwort da), error (Anfrage gescheitert).
export default function BackendStatus() {
  const [state, setState] = useState({ status: 'loading' })
  // Jede Erhöhung dieser Zahl startet die Prüfung neu (Knopf „Erneut prüfen“).
  const [versuch, setVersuch] = useState(0)

  useEffect(() => {
    // Wird die Komponente entfernt, bevor die Antwort kommt, darf sie den Zustand nicht mehr setzen.
    let abgebrochen = false

    setState({ status: 'loading' })
    getHealth()
      .then((data) => {
        if (!abgebrochen) setState({ status: 'ok', data })
      })
      .catch((error) => {
        if (!abgebrochen) setState({ status: 'error', message: beschreibeFehler(error) })
      })

    return () => {
      abgebrochen = true
    }
  }, [versuch])

  return (
    <section className={`status status--${tone(state)}`} role="status" aria-live="polite">
      <p className="status__text">{text(state)}</p>
      <button type="button" onClick={() => setVersuch(versuch + 1)} disabled={state.status === 'loading'}>
        Erneut prüfen
      </button>
    </section>
  )
}

function tone(state) {
  if (state.status === 'loading') return 'laden'
  if (state.status === 'error') return 'fehler'
  return state.data.wissenBereit && state.data.laufzeitBereit !== false ? 'ok' : 'warnung'
}

function text(state) {
  if (state.status === 'loading') return 'Verbinde mit dem Backend …'
  if (state.status === 'error') return state.message
  const { laufzeitBereit, wissenBereit, seiten, version } = state.data
  if (laufzeitBereit === false) return 'Backend erreichbar, aber die Laufzeit ist nicht bereit.'
  if (!wissenBereit) return 'Wissensbasis nicht verfügbar.'
  const umfang = seiten === null ? '' : ` (${seiten} Seiten)`
  return `Backend erreichbar · Wissensbasis bereit${umfang}${version ? ` · Version ${version}` : ''}`
}
