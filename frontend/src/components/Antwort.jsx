import { Brain, Check, Copy, CornerDownRight, FilePenLine, Info, RotateCcw } from 'lucide-react'
import { useEffect, useState } from 'react'
import Markdown from './Markdown.jsx'
import Quellen from './Quellen.jsx'
import QuellenSuche from './QuellenSuche.jsx'
import './gedaechtnis.css'

// Eine Antwort des Lotsen: Text als Markdown mit Quellenverweisen, aufklappbare Quellen mit markierten
// Belegstellen, Aktionen. Ein Abzeichen gibt es nur, wenn die Antwort nicht belegt oder aufgezeichnet ist.
// Mit Erklärung zeigen wir den Gesprächstext. Originalbelege bleiben in den aufklappbaren Quellen,
// statt den gleichen Inhalt als zweiten Textblock in der Unterhaltung zu wiederholen.
export default function Antwort({ nachricht, gesperrt = false, onSchnellantwort, onFormularVorbereiten, onWiederholen }) {
  const { daten } = nachricht
  if (daten.status === 'formular') {
    return <article className="antwort" aria-label="Formularvorbereitung">
      <p>{daten.antwort}</p>
      <div className="aktionen"><button type="button" className="knopf knopf--rahmen" disabled={gesperrt || !onFormularVorbereiten}
        onClick={onFormularVorbereiten}><FilePenLine aria-hidden="true" /> Formular vorbereiten</button></div>
      {!onFormularVorbereiten && <p>Formulare sind im Live-Modus verfügbar.</p>}
    </article>
  }
  if (daten.status === 'rueckfrage' && daten.rueckfrage) {
    return <Rueckfrage rueckfrage={daten.rueckfrage} gesperrt={gesperrt} onSchnellantwort={onSchnellantwort} />
  }
  if (daten.status === 'direkt') {
    return (
      <article className="antwort" aria-label="Antwort des SV-Lotsen">
        <Markdown text={daten.antwort} quellenIds={[]} />
        <GedaechtnisHinweis gedaechtnis={daten.gedaechtnis} />
      </article>
    )
  }
  return <BelegteAntwort nachricht={nachricht} gesperrt={gesperrt} onSchnellantwort={onSchnellantwort} onWiederholen={onWiederholen} />
}

// Rückfrage des Lotsen wie in einem Gespräch: eine Frage, ein Satz dazu, warum er fragt, und Antwortknöpfe.
// Ein Klick schickt die Antwort als nächste Nachricht; frei tippen geht immer auch.
function Rueckfrage({ rueckfrage, gesperrt, onSchnellantwort }) {
  return (
    <article className="antwort rueckfrage" aria-label="Rückfrage des SV-Lotsen">
      <p className="rueckfrage__frage">{rueckfrage.frage}</p>
      {rueckfrage.warum && <p className="rueckfrage__warum">{rueckfrage.warum}</p>}
      {onSchnellantwort && (
        <Schnellantworten antworten={rueckfrage.optionen} gesperrt={gesperrt} onWahl={onSchnellantwort} label="Antworten zur Auswahl" />
      )}
    </article>
  )
}

// Wie „Erinnerung aktualisiert“ in ChatGPT: zeigt beim Darüberfahren, was gemerkt oder vergessen wurde.
function GedaechtnisHinweis({ gedaechtnis }) {
  if (!gedaechtnis) return null
  const zeilen = [
    ...gedaechtnis.gemerkt.map((text) => `Gemerkt: ${text}`),
    ...gedaechtnis.vergessen.map((text) => `Vergessen: ${text}`),
  ]
  return (
    <p className="gedaechtnis-hinweis" title={zeilen.join('\n')}>
      <Brain aria-hidden="true" /> Gedächtnis aktualisiert
      <span className="sr-only">: {zeilen.join('; ')}</span>
    </p>
  )
}

function Schnellantworten({ antworten, gesperrt, onWahl, label, folgefragen = false }) {
  return (
    <div className={`schnellantworten${folgefragen ? ' schnellantworten--folge' : ''}`} role="group" aria-label={label}>
      {antworten.map((antwort) => (
        <button key={antwort} type="button" className="vorschlag" disabled={gesperrt} onClick={() => onWahl(antwort)}>
          {folgefragen && <CornerDownRight aria-hidden="true" />}
          {antwort}
        </button>
      ))}
    </div>
  )
}

function BelegteAntwort({ nachricht, gesperrt, onSchnellantwort, onWiederholen }) {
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
      <GedaechtnisHinweis gedaechtnis={daten.gedaechtnis} />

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
        <KopierKnopf text={daten.erklaerung?.text || daten.antwort} />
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

      {onSchnellantwort && daten.vorschlaege?.length > 0 && (
        <Schnellantworten
          antworten={daten.vorschlaege}
          gesperrt={gesperrt}
          onWahl={onSchnellantwort}
          label="Mögliche nächste Fragen"
          folgefragen
        />
      )}
    </article>
  )
}

// Ohne Erklärung bleibt eine nicht belegte Antwort sichtbar, etwa bei einer ehrlichen Nichtwissen-Antwort.
// Belegte Zitate zeigen wir nie als eigenen Textblock, nur markiert in den Quellen.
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
