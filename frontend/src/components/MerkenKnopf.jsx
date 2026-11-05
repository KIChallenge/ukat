import { useFall } from '../FallKontext.jsx'
import { speicherId } from '../api/normalisieren.js'

// „Merken“-Schalter für eine Fundstelle (aus der Suche oder aus einer Antwort).
// aria-pressed sagt Screenreadern, ob die Stelle gerade gemerkt ist.
export default function MerkenKnopf({ fundstelle }) {
  const { istGemerkt, merken, vergessen } = useFall()
  const gemerkt = istGemerkt(fundstelle)

  return (
    <button
      type="button"
      className="knopf--leise nicht-drucken"
      aria-pressed={gemerkt}
      onClick={() => (gemerkt ? vergessen(speicherId(fundstelle)) : merken(fundstelle))}
    >
      {gemerkt ? 'Gemerkt ✓ (entfernen)' : 'Zu „Mein Fall“ merken'}
    </button>
  )
}
