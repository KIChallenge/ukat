import { useEffect, useRef, useState } from 'react'
import './begleiter.css'
import { schluesselAusAdresse } from './geheim.js'
import Diagnose from './Diagnose.jsx'
import { normalisiereCode, oeffneZuschauer, wegAusAdresse } from './kanal.js'
import { beobachteZeiger, erzeugeLaser, pruefeMaus, pruefeZeiger } from './zeiger.js'

// Seite der mitschauenden Person (Adresse /?mitschauen=CODE).
// Technischer Beweis „nur zusehen“:
//  1. Das Abbild der Seite liegt in einem iframe mit sandbox="allow-same-origin" (OHNE allow-scripts): Es kann kein
//     Skript laufen. Wir prüfen das nach dem Aufbau (sandboxSicher) und zeigen sonst nichts an.
//  2. iframe und Abbild haben pointer-events: none und sind „inert“: kein Klick, keine Taste, kein Fokus kommt hinein.
//  3. Eine eigene, durchsichtige Schicht darüber liest nur Koordinaten und sendet {type:"zeiger", x, y, t}.
//  4. Die Gegenseite nimmt nur diese eine Nachricht an (pruefeZeiger) und tut damit nichts außer einen Punkt zu malen.

export const TEXTE = {
  verbindet: 'Verbindung wird hergestellt …',
  warteBild: 'Verbunden. Das Bild wird geladen …',
  verbunden: 'Verbunden. Sie sehen den Bildschirm der anderen Person.',
  besetzt: 'Es schaut schon jemand anderes zu. Pro Code kann nur eine Person mitschauen.',
  abgelaufen: 'Der Code ist abgelaufen. Bitten Sie die Person, einen neuen Code zu zeigen.',
  beendet: 'Das Mitschauen wurde beendet. Danke fürs Zusehen.',
  getrennt: 'Die Verbindung ist abgebrochen. Bitten Sie die Person, einen neuen Code zu zeigen.',
  keinHost:
    'Wir finden die andere Person nicht. Bitte prüfen Sie, ob bei ihr noch der Code zu sehen ist, und halten Sie die Kamera noch einmal darauf.',
  ungueltig: 'Diese Adresse ist nicht gültig. Bitte halten Sie die Kamera noch einmal auf den Code.',
  unsicher: 'Aus Sicherheitsgründen wurde die Ansicht gestoppt. Bitte laden Sie die Seite neu.',
  keinHttps: 'Diese Adresse ist nicht sicher (ohne https). Bitte öffnen Sie den Link noch einmal über den QR-Code.',
  keinBild:
    'Verbunden, aber das Bild kommt nicht an. Bitte versuchen Sie es noch einmal; hilft das nicht, öffnen Sie unten „Technische Details“.',
}

// So lange warten wir nach „verbunden“ höchstens auf das erste Bild, dann gibt es eine lesbare Meldung statt endlosem Laden.
export const ERSTES_BILD_ZEITLIMIT_MS = 20000

// Nur „allow-same-origin“ ist erlaubt (rrweb braucht es zum Aufbau). Skripte, Formulare, Fenster: alles gesperrt.
export function sandboxSicher(iframe) {
  if (!iframe || !iframe.hasAttribute('sandbox')) return false
  const erlaubt = Array.from(iframe.sandbox)
  return erlaubt.every((wort) => wort === 'allow-same-origin')
}

const istObjekt = (wert) => wert !== null && typeof wert === 'object' && !Array.isArray(wert)
const MAX_EREIGNISSE_PRO_PAKET = 5000

export default function Zuschauer({ code: codeVorgabe }) {
  const code = normalisiereCode(codeVorgabe ?? new URLSearchParams(window.location.search).get('mitschauen'))
  const [status, setStatus] = useState(code ? 'verbindet' : 'ungueltig')
  const [hinweis, setHinweis] = useState(null)
  const [mass, setMass] = useState(null) // Größe des Bildschirms der anderen Person
  const [flaeche, setFlaeche] = useState({ b: 0, h: 0 })
  const buehneRef = useRef(null)
  const wurzelRef = useRef(null)
  const leinwandRef = useRef(null)
  const fangRef = useRef(null)
  const kanalRef = useRef(null)
  const laserRef = useRef(null)
  const mausRef = useRef(null)

  // Platz für das Abbild messen
  useEffect(() => {
    const el = buehneRef.current
    if (!el) return undefined
    const messen = () => setFlaeche({ b: el.clientWidth, h: el.clientHeight })
    messen()
    const beobachter = new ResizeObserver(messen)
    beobachter.observe(el)
    return () => beobachter.disconnect()
  }, [])

  // Verbindung und Abbild
  useEffect(() => {
    if (!code) return undefined
    let weg = false
    let replayer = null
    let kanal = null
    const laser = erzeugeLaser(leinwandRef.current)
    laserRef.current = laser
    let zeit = 0

    const seiteVerlassen = () => kanal?.schliessen()
    window.addEventListener('pagehide', seiteVerlassen)

    ;(async () => {
      try {
        const [{ Replayer }] = await Promise.all([import('rrweb'), import('rrweb/dist/style.css')])
        if (weg) return
        replayer = new Replayer([], {
          root: wurzelRef.current,
          liveMode: true,
          mouseTail: false,
          showWarning: false,
          showDebug: false,
          triggerFocus: false,
          skipInactive: false,
          // Eigene Elemente des Gastgebers (Leiste, roter Punkt) sind „rr-block“ und kommen nur als graue Platzhalter an:
          // Die zeigen wir nicht. Die CSS-Regeln des Zuschauers gelten nicht im Abbild, deshalb wird sie hier eingefügt.
          insertStyleRules: ['.rr-block { display: none !important; }'],
        })
        wurzelRef.current.inert = true
        if (!sandboxSicher(replayer.iframe)) {
          replayer.destroy?.()
          replayer = null
          setStatus('unsicher')
          return
        }
        replayer.on('resize', (d) => {
          if (d?.width > 0 && d?.height > 0) setMass({ b: d.width, h: d.height })
        })
        replayer.startLive()

        const verbunden = await oeffneZuschauer({ code, art: wegAusAdresse(), schluessel: schluesselAusAdresse() })
        if (weg) {
          verbunden.kanal?.schliessen()
          return
        }
        if (!verbunden.kanal) {
          replayer.destroy?.()
          replayer = null
          setStatus(verbunden.fehler)
          return
        }
        kanal = verbunden.kanal
        kanalRef.current = kanal
        setHinweis(verbunden.hinweis)
        setStatus(kanal.status())
        kanal.onStatus((s) => setStatus(s))
        kanal.onNachricht((body) => {
          if (!istObjekt(body)) return
          if (body.type === 'zeiger') {
            const z = pruefeZeiger(body)
            if (z) laser.punkt(z.x, z.y)
          } else if (body.type === 'maus') {
            const m = pruefeMaus(body)
            const el = mausRef.current
            if (m && el) {
              el.style.left = `${m.x * 100}%`
              el.style.top = `${m.y * 100}%`
              el.style.opacity = '1'
            }
          } else if (body.type === 'ereignisse' && Array.isArray(body.e)) {
            for (const ereignis of body.e.slice(0, MAX_EREIGNISSE_PRO_PAKET)) {
              if (!istObjekt(ereignis) || typeof ereignis.type !== 'number') continue
              // Die Uhr des anderen Geräts kann abweichen: Wir setzen die eigene Ankunftszeit ein (Reihenfolge bleibt).
              zeit = Math.max(Date.now(), zeit + 1)
              ereignis.timestamp = zeit
              replayer.addEvent(ereignis)
            }
          }
        })
      } catch {
        if (!weg) setStatus('keinHost')
      }
    })()

    return () => {
      weg = true
      window.removeEventListener('pagehide', seiteVerlassen)
      kanal?.schliessen()
      kanalRef.current = null
      laser.stopp()
      laserRef.current = null
      replayer?.destroy?.()
    }
  }, [code])

  // Zeigen: nur Koordinaten, bezogen auf das Abbild
  useEffect(() => {
    const fang = fangRef.current
    if (!fang || status !== 'verbunden') return undefined
    return beobachteZeiger(
      fang,
      (x, y) => {
        laserRef.current?.punkt(x, y)
        kanalRef.current?.senden({ type: 'zeiger', x, y, t: Date.now() })
      },
      { bereich: () => fang },
    )
  }, [status, mass])

  const [gesehen, setGesehen] = useState(false)
  useEffect(() => {
    if (status === 'verbunden' && mass) setGesehen(true)
  }, [status, mass])
  useEffect(() => {
    if (status !== 'verbunden' || gesehen) return undefined
    const uhr = setTimeout(() => {
      kanalRef.current?.schliessen()
      kanalRef.current = null
      setStatus('keinBild')
    }, ERSTES_BILD_ZEITLIMIT_MS)
    return () => clearTimeout(uhr)
  }, [status, gesehen])

  const faktor = mass && flaeche.b && flaeche.h ? Math.min(flaeche.b / mass.b, flaeche.h / mass.h) : 1
  const kasten = mass ? { width: mass.b * faktor, height: mass.h * faktor } : { width: 0, height: 0 }
  const laeuft = status === 'verbunden'
  const text =
    status === 'verbunden' && !gesehen ? TEXTE.warteBild : (TEXTE[status] ?? TEXTE.verbindet)
  const fehler = !['verbindet', 'verbunden'].includes(status)

  function verlassen() {
    kanalRef.current?.schliessen()
    kanalRef.current = null
    setStatus('beendet')
  }

  return (
    <div className="zuschauer">
      <header className="zuschauer__kopf">
        <p className="zuschauer__regel">Sie sehen nur zu und können zeigen, nicht bedienen.</p>
        <div className="zuschauer__zeile">
          <p className={`zuschauer__status${fehler ? ' zuschauer__status--fehler' : ''}`} role="status">
            {text}
          </p>
          {laeuft && (
            <button type="button" className="begleiter-taste zuschauer__ende" onClick={verlassen}>
              Beenden
            </button>
          )}
          {['besetzt', 'getrennt', 'keinHost', 'unsicher', 'keinBild', 'keinHttps'].includes(status) && (
            <button type="button" className="begleiter-taste begleiter-taste--haupt" onClick={() => window.location.reload()}>
              Noch einmal versuchen
            </button>
          )}
        </div>
        {hinweis && <p className="zuschauer__hinweis">{hinweis}</p>}
        {(fehler || !gesehen) && <Diagnose art={kanalRef.current?.art ?? (fehler ? 'auto' : 'internet')} status={text} />}
      </header>

      <div className="zuschauer__buehne" ref={buehneRef}>
        <div className="zuschauer__kasten" style={{ ...kasten, visibility: mass && laeuft ? 'visible' : 'hidden' }}>
          <div
            className="zuschauer__spiegel"
            ref={wurzelRef}
            style={{ width: mass?.b, height: mass?.h, transform: `scale(${faktor})` }}
            aria-hidden="true"
          />
          <svg className="zuschauer__maus" ref={mausRef} width="20" height="26" viewBox="0 0 20 26" aria-hidden="true">
            <path d="M2 2 L2 21 L7 16.5 L10.5 24 L13.5 22.6 L10 15.4 L17 15 Z" fill="#fff" stroke="#111" strokeWidth="1.6" strokeLinejoin="round" />
          </svg>
          <canvas className="zuschauer__laser" ref={leinwandRef} aria-hidden="true" />
          <div className="zuschauer__fang" ref={fangRef} aria-label="Hier können Sie zeigen" />
        </div>
      </div>
    </div>
  )
}
