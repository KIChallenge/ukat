import { useFall } from '../FallKontext.jsx'
import { treffernId } from '../fall.js'

// „Merken“-Schalter für eine Fundstelle (aus der Suche oder aus einer Antwort).
// aria-pressed sagt Screenreadern, ob die Stelle gerade gemerkt ist.
export default function MerkenKnopf({ treffer }) {
  const { istGemerkt, merken, vergessen } = useFall()
  const gemerkt = istGemerkt(treffer)

  return (
    <button
      type="button"
      className="knopf--leise nicht-drucken"
      aria-pressed={gemerkt}
      onClick={() => (gemerkt ? vergessen(treffernId(treffer)) : merken(treffer))}
    >
      {gemerkt ? 'Gemerkt ✓ (entfernen)' : 'Zu „Mein Fall“ merken'}
    </button>
  )
}
