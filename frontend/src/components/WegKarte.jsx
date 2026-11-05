import AngabeTag from './AngabeTag.jsx'
import BelegChip from './BelegChip.jsx'

// Wegkarte im Gespräch: „Könnte passen, weil …“ mit dem ersten Satz der Leistungsbeschreibung (wörtlich, Serifenschrift),
// den Belegen und der Stelle, die entscheidet. Sie sagt nie „Sie haben Anspruch“.
export default function WegKarte({ karte, onBeleg }) {
  return (
    <section className="weg" aria-label={`Weg: ${karte.titel}`}>
      <p className="weg__kopf">
        <strong>{karte.titel}</strong>{' '}
        {karte.hauptleistung && <span className="abzeichen">Hauptleistung</span>} {karte.angabe && <AngabeTag />}
      </p>
      {karte.grund && (
        <p className="weg__grund">
          <span className="weg__weil">Könnte passen, weil</span> <q className="zitat">{karte.grund}</q>
        </p>
      )}
      {karte.belege.length > 0 && (
        <p className="weg__belege">
          {karte.belege.map((beleg) => (
            <BelegChip key={`${beleg.zitat}|${beleg.text}`} beleg={beleg} onBeleg={onBeleg} />
          ))}
        </p>
      )}
      {karte.entscheidet.length > 0 && (
        <p className="hinweis hinweis--eng">Das entscheidet: {karte.entscheidet.join(', ')}. Mehr dazu in der Akte.</p>
      )}
    </section>
  )
}
