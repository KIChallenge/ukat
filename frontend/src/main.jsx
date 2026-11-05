import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.jsx'
import FehlerGrenze from './components/FehlerGrenze.jsx'

// Einstiegspunkt: sucht <div id="root"> in index.html und zeichnet dort die App.
createRoot(document.getElementById('root')).render(
  <StrictMode>
    <FehlerGrenze>
      <App />
    </FehlerGrenze>
  </StrictMode>,
)
