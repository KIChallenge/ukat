import Icon from './Icon.jsx'

// Beleg-Chip: kleine Marke mit der Quelle („§ 4 Abs. 1 BPGG“, „ÖGK Serviceratgeber 2026, S. 48–49“). Ein Klick öffnet
// die Seitenleiste mit der Aussage, der Quelle, der Seite oder dem Paragrafen und dem Stand.
export default function BelegChip({ beleg, onBeleg }) {
  return (
    <button type="button" className="beleg-chip" aria-haspopup="dialog" onClick={() => onBeleg?.(beleg)}>
      <Icon name="shield-check" size={14} /> {beleg.zitat}
    </button>
  )
}
