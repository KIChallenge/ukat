import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
// Schriften der Sozialversicherung (Roboto, Roboto Condensed), lokal mitgeliefert: kein Abruf bei Google
import '@fontsource/roboto/400.css'
import '@fontsource/roboto/500.css'
import '@fontsource/roboto/700.css'
import '@fontsource/roboto-condensed/600.css'
import '@fontsource/roboto-condensed/700.css'
import './index.css'
import App from './App.jsx'
import BegleiterWeiche from './begleiter/Weiche.jsx'

// Einstiegspunkt: sucht <div id="root"> in index.html und zeichnet dort die App.
createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BegleiterWeiche><App /></BegleiterWeiche>
  </StrictMode>,
)
