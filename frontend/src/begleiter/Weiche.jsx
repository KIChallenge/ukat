import { lazy, Suspense } from 'react'

// Entscheidet beim Start anhand der Adresse, was gezeigt wird:
//   /?mitschauen=CODE          -> Seite der mitschauenden Person (ohne Anmeldung, ohne die normale App)
//   /?bausteine=begleiter      -> Prüfstand: Gastgeber und Zuschauer nebeneinander
//   sonst                      -> die normale App (children)
const Zuschauer = lazy(() => import('./Zuschauer.jsx'))
const Pruefstand = lazy(() => import('./Pruefstand.jsx'))

export default function BegleiterWeiche({ children }) {
  let suche
  try {
    suche = new URLSearchParams(window.location.search)
  } catch {
    return children
  }
  if (suche.has('mitschauen')) {
    return (
      <Suspense fallback={null}>
        <Zuschauer />
      </Suspense>
    )
  }
  if (suche.get('bausteine') === 'begleiter') {
    return (
      <Suspense fallback={null}>
        <Pruefstand />
      </Suspense>
    )
  }
  return children
}
