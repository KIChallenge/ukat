import { Check, Copy, Info, RotateCcw } from 'lucide-react'
import { useEffect, useState } from 'react'
import Markdown from './Markdown.jsx'
import Quellen from './Quellen.jsx'
import QuellenSuche from './QuellenSuche.jsx'

// Eine Antwort des Lotsen: Text als Markdown mit Quellenverweisen, aufklappbare Quellen mit markierten
// Belegstellen, Aktionen. Ein Abzeichen gibt es nur, wenn die Antwort nicht belegt oder aufgezeichnet ist.
// Mit Erklärung (KI-Umschreibung aus dem Stream) wird nur sie gezeigt; die geprüften Originalzitate bleiben
// getrennt im Quellen-Bereich sichtbar (docs/frontend-api.md: Umschreibung nie mit wörtlichen Zitaten vermischen).
export default function Antwort({ nachricht, gesperrt = false, onWiederholen }) {
  const { daten, demo } = nachricht
  const belegt = daten.status === 'belegt'
  const quellenIds = daten.quellen.map((quelle) => quelle.id)
  // Ohne Erklärung sind die Quellen mit den Zitaten der eigentliche Inhalt, also gleich offen
  const [quellenOffen, setQuellenOffen] = useState(!daten.erklaerung?.text)
  const [ziel, setZiel] = useState(null) // { id, mal }: mal ändert sich bei jedem Klick, auch auf dieselbe Quelle

  const ankerPraefix = `quelle-${nachricht.id}`

  useEffect(() => {
    if (!ziel) return undefined
    document.getElementById(`${ankerPraefix}-${ziel.id}`)?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    const timer = setTimeout(() => setZiel(null), 1600)
    return () => clearTimeout(timer)
  }, [ziel, ankerPraefix])

  function zeigeQuelle(id) {
    setQuellenOffen(true)
    setZiel({ id, mal: Date.now() })
  }

  return (
    <article className="antwort" aria-label="Antwort des SV-Lotsen">
      {(!belegt || demo) && (
        <p className="antwort__status">
          {!belegt && (
            <span className="abzeichen abzeichen--offen">
              <Info aria-hidden="true" /> Nicht belegt
            </span>
          )}
          {demo && <span className="abzeichen abzeichen--demo">Aufgezeichnete Fundstellen, nicht live</span>}
        </p>
      )}

      <AntwortText daten={daten} quellenIds={quellenIds} onVerweis={zeigeQuelle} />

      {belegt && daten.quellen.length > 0 && (
        <Quellen
          quellen={daten.quellen}
          aussagen={daten.aussagen}
          offen={quellenOffen}
          onUmschalten={() => setQuellenOffen(!quellenOffen)}
          ankerPraefix={ankerPraefix}
          hervorgehoben={ziel?.id ?? null}
        />
      )}

      {!belegt && <QuellenSuche frage={nachricht.frage} />}

      <div className="aktionen">
        <KopierKnopf text={[daten.erklaerung?.text, daten.antwort].filter(Boolean).join('\n\n')} />
        <button
          type="button"
          className="icon-knopf icon-knopf--klein"
          aria-label="Erneut fragen"
          title="Erneut fragen"
          disabled={gesperrt}
          onClick={() => onWiederholen()}
        >
          <RotateCcw aria-hidden="true" />
        </button>
      </div>
    </article>
  )
}

// Nur die Erklärung als Text; die geprüften Zitate stehen markiert im Quellen-Bereich.
// Nicht belegte Antworten haben keine Zitate, ihr Hinweistext bleibt sichtbar.
function AntwortText({ daten, quellenIds, onVerweis }) {
  const text = daten.erklaerung?.text || (daten.status === 'belegt' ? '' : daten.antwort)
  if (!text) return null
  return <Markdown text={text} quellenIds={quellenIds} onVerweis={onVerweis} />
}

function KopierKnopf({ text }) {
  const [kopiert, setKopiert] = useState(false)

  useEffect(() => {
    if (!kopiert) return undefined
    const timer = setTimeout(() => setKopiert(false), 2000)
    return () => clearTimeout(timer)
  }, [kopiert])

  async function kopieren() {
    try {
      await navigator.clipboard.writeText(text)
      setKopiert(true)
    } catch {
      // Ohne Zwischenablage-Recht (z. B. unsicherer Kontext) passiert einfach nichts
    }
  }

  return (
    <button
      type="button"
      className="icon-knopf icon-knopf--klein"
      aria-label={kopiert ? 'Kopiert' : 'Antwort kopieren'}
      title={kopiert ? 'Kopiert' : 'Kopieren'}
      onClick={kopieren}
    >
      {kopiert ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
    </button>
  )
}
