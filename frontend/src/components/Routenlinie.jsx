import { ROUTE, istBenutzbar } from '../route.js'
import Icon from './Icon.jsx'

// Die Routenlinie: senkrecht am Rand der Akte (Desktop), waagerecht und kompakt auf kleinen Bildschirmen.
// Erledigte Stationen sind gefüllt, die aktuelle trägt aria-current. Nicht benutzbare Stationen bleiben mit der Tastatur
// erreichbar (aria-disabled statt disabled), tun aber nichts.
export default function Routenlinie({ erledigt, aktuell, praesentation, zaehler = {}, onWahl }) {
  return (
    <nav className="routenlinie nicht-drucken" aria-label="Ihr Weg">
      <ol>
        {ROUTE.map((station, index) => {
          const benutzbar = istBenutzbar(station, praesentation)
          const klassen = ['route__knoten']
          if (erledigt.has(station.id)) klassen.push('route__knoten--erledigt')
          if (index === aktuell) klassen.push('route__knoten--aktuell')
          if (!benutzbar) klassen.push('route__knoten--folgt')
          return (
            <li key={station.id} className="route__eintrag">
              <button
                type="button"
                className={klassen.join(' ')}
                aria-current={index === aktuell ? 'step' : undefined}
                aria-disabled={benutzbar ? undefined : 'true'}
                title={benutzbar ? undefined : 'Folgt in einer späteren Version'}
                onClick={() => benutzbar && onWahl(index)}
              >
                <span className="route__punkt">
                  <Icon name={station.icon} size={18} />
                </span>
                <span className="route__text">
                  {station.label}
                  {zaehler[station.id] > 0 && <span className="zaehler">{zaehler[station.id]}</span>}
                  {!benutzbar && <span className="route__folgt"> (folgt)</span>}
                </span>
              </button>
            </li>
          )
        })}
      </ol>
    </nav>
  )
}
