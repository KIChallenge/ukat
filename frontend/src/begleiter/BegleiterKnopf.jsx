import { Eye } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import './begleiter.css'
import Diagnose from './Diagnose.jsx'
import { CODE_GUELTIG_MS, codeAnzeige, neuerCode, oeffneHost, wegAusAdresse } from './kanal.js'
import { starteSpiegel } from './spiegel.js'
import { beobachteZeiger, erzeugeLaser, pruefeZeiger } from './zeiger.js'

// Knopf für die Kopfleiste. Ablauf: Knopf -> Einwilligung -> QR-Code zeigen -> Person schaut zu (Leiste „Mitschauen aktiv“).
// Alles Sichtbare dieser Funktion trägt die Klasse „rr-block“: Es wird der mitschauenden Person nicht gezeigt.

const AKTIV_KLASSE = 'begleiter-aktiv'

// Nur für den Prüfstand (/?bausteine=begleiter): Steckt die Seite in einem iframe, erfährt das Elternfenster den Code.
function meldeCode(code, schluessel = null) {
  try {
    if (window.parent !== window) window.parent.postMessage({ begleiter: 'code', code, schluessel }, window.location.origin)
  } catch {
    /* kein Elternfenster erreichbar: nichts zu tun */
  }
}

// Ein Handy kann „localhost“ nicht öffnen: Der QR-Code zeigt immer auf die Adresse, die dieser Browser gerade nutzt.
const NUR_LOKAL = ['localhost', '127.0.0.1', '[::1]'].includes(window.location.hostname)

function mitschauAdresse(code, zusatz, schluessel) {
  return `${window.location.origin}/?mitschauen=${code}${zusatz}${schluessel ? `#k=${schluessel}` : ''}`
}

function minutenText(ms) {
  const s = Math.max(0, Math.ceil(ms / 1000))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

export default function BegleiterKnopf({ klein = false }) {
  // 'aus' | 'einwilligung' | 'wartet' | 'aktiv' | 'abgelaufen' | 'fehler'
  const [phase, setPhase] = useState('aus')
  const [code, setCode] = useState(null)
  const [schluessel, setSchluessel] = useState(null)
  const [bild, setBild] = useState(null)
  const [restMs, setRestMs] = useState(CODE_GUELTIG_MS)
  const [meldung, setMeldung] = useState(null)
  const [kopiert, setKopiert] = useState(false)
  const sitzung = useRef(null)
  const startet = useRef(false)

  const weg = wegAusAdresse()
  const zusatz = weg === 'geraet' ? '&weg=geraet' : ''
  const link = code ? mitschauAdresse(code, zusatz, schluessel) : ''
  const [verbindungsart, setVerbindungsart] = useState('auto')
  const [rueckfall, setRueckfall] = useState(null)
  const [hinweisText, setHinweisText] = useState(null)
  const hinweisUhr = useRef(0)
  const zeigeHinweis = useCallback((text) => {
    setHinweisText(text)
    clearTimeout(hinweisUhr.current)
    hinweisUhr.current = setTimeout(() => setHinweisText(null), 6000)
  }, [])

  const aufraeumen = useCallback(() => {
    const s = sitzung.current
    sitzung.current = null
    if (!s) return
    clearInterval(s.uhr)
    s.stoppSpiegel?.stopp()
    s.kanal?.schliessen()
    document.documentElement.classList.remove(AKTIV_KLASSE)
  }, [])

  // Beim Verlassen der Seite alles sauber schließen (auch beim Neuladen oder Schließen des Fensters)
  useEffect(() => {
    window.addEventListener('pagehide', aufraeumen)
    return () => {
      window.removeEventListener('pagehide', aufraeumen)
      aufraeumen()
    }
  }, [aufraeumen])

  function beenden(naechstePhase = 'aus', text = null) {
    aufraeumen()
    setCode(null)
    setSchluessel(null)
    setBild(null)
    setMeldung(text)
    setPhase(naechstePhase)
    meldeCode(null)
  }

  async function starten() {
    if (startet.current || sitzung.current) return
    startet.current = true
    setMeldung(null)
    setKopiert(false)
    const neu = neuerCode()
    const gueltigBis = Date.now() + CODE_GUELTIG_MS
    try {
      const { kanal, hinweis, schluessel: geheim } = await oeffneHost({ code: neu, gueltigBis, art: weg })
      setVerbindungsart(kanal.art)
      setRueckfall(hinweis)
      const s = { kanal, hinweis, gueltigBis, stoppSpiegel: null, uhr: 0 }
      sitzung.current = s

      kanal.onNachricht((body) => {
        // Die einzige erlaubte Nachricht der mitschauenden Person ist der Zeiger. Alles andere wird verworfen.
        const zeiger = pruefeZeiger(body)
        if (zeiger) s.laser?.punkt(zeiger.x, zeiger.y)
      })

      kanal.onStatus((status, grund) => {
        if (sitzung.current !== s) return
        if (status === 'verbunden') {
          zeigeHinweis('Eine Person schaut jetzt mit.')
          s.stoppSpiegel?.stopp()
          setMeldung(null)
          setPhase('aktiv')
          starteSpiegel({ senden: (body) => kanal.senden(body) }).then((spiegel) => {
            if (sitzung.current === s && kanal.status() === 'verbunden') s.stoppSpiegel = spiegel
            else spiegel.stopp()
          })
        } else if (status === 'wartet') {
          if (grund) zeigeHinweis('Die Person schaut nicht mehr mit.')
          s.stoppSpiegel?.stopp()
          s.stoppSpiegel = null
          if (Date.now() > s.gueltigBis) {
            beenden('abgelaufen')
          } else {
            setMeldung(
              grund
                ? 'Die Verbindung zur anderen Person ist abgebrochen. Sie können den Code noch einmal zeigen.'
                : null,
            )
            setPhase('wartet')
          }
        }
      })

      const { default: QR } = await import('qrcode')
      const url = mitschauAdresse(neu, zusatz, geheim)
      const daten = await QR.toDataURL(url, {
        errorCorrectionLevel: 'M',
        margin: 1,
        width: 280,
        color: { dark: '#001e50', light: '#ffffff' },
      })

      setCode(neu)
      setSchluessel(geheim)
      setBild(daten)
      setRestMs(gueltigBis - Date.now())
      setPhase('wartet')
      meldeCode(neu, geheim)

      s.uhr = setInterval(() => {
        const rest = s.gueltigBis - Date.now()
        setRestMs(rest)
        if (rest <= 0 && kanal.status() === 'wartet') beenden('abgelaufen')
      }, 500)
    } catch {
      beenden('fehler')
    } finally {
      startet.current = false
    }
  }

  // Roter Punkt: eigene Bewegungen zeigen und senden, Bewegungen der anderen Person zeichnen
  const leinwandRef = useRef(null)
  useEffect(() => {
    if (phase !== 'aktiv') return undefined
    const s = sitzung.current
    const leinwand = leinwandRef.current
    if (!s || !leinwand) return undefined
    document.documentElement.classList.add(AKTIV_KLASSE)
    const laser = erzeugeLaser(leinwand)
    s.laser = laser
    // Der eigene Mauszeiger bleibt ein normaler Zeiger. Er wird nur gemeldet, die Begleitperson sieht ihn als Pfeil.
    const stoppen = beobachteZeiger(window, (x, y) => s.kanal.senden({ type: 'maus', x, y }), { nurMaus: true })
    return () => {
      stoppen()
      laser.stopp()
      s.laser = null
      document.documentElement.classList.remove(AKTIV_KLASSE)
    }
  }, [phase])

  // Dialoge: das eingebaute <dialog> (Escape, Fokus, Hintergrund sperren)
  const dialogRef = useRef(null)
  const dialogOffen = phase === 'einwilligung' || phase === 'wartet' || phase === 'abgelaufen' || phase === 'fehler'
  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (dialogOffen && !dialog.open) dialog.showModal()
    if (!dialogOffen && dialog.open) dialog.close()
  }, [dialogOffen, phase])

  async function linkKopieren() {
    try {
      await navigator.clipboard.writeText(link)
      setKopiert(true)
    } catch {
      setMeldung('Das Kopieren hat nicht geklappt. Bitte lassen Sie die Person die Kamera auf den Code halten.')
    }
  }

  const schliesseDialog = () => {
    if (phase === 'wartet') beenden('aus')
    else if (phase === 'einwilligung' || phase === 'abgelaufen' || phase === 'fehler') beenden('aus')
  }

  return (
    <>
      <button
        type="button"
        className={`begleiter-knopf${klein ? ' begleiter-knopf--klein' : ''}`}
        onClick={() => setPhase('einwilligung')}
        disabled={phase !== 'aus'}
        aria-label="Jemanden mitschauen lassen"
        title="Jemanden mitschauen lassen"
      >
        <Eye aria-hidden="true" />
        <span className="begleiter-knopf__text">Mitschauen</span>
      </button>

      {createPortal(
        <>
          {dialogOffen && (
            <dialog
              ref={dialogRef}
              className="begleiter-dialog rr-block"
              aria-labelledby="begleiter-titel"
              onCancel={(e) => {
                e.preventDefault()
                schliesseDialog()
              }}
            >
              {phase === 'einwilligung' && (
                <>
                  <h2 id="begleiter-titel">Jemanden mitschauen lassen?</h2>
                  <ul className="begleiter-liste">
                    <li>
                      Eine Person, der Sie vertrauen, sieht Ihren Bildschirm auf ihrem Handy oder Computer. Sie sieht
                      auch Ihre Fragen und die Antworten.
                    </li>
                    <li>
                      Die Person kann <strong>nur zusehen und zeigen</strong>, mit einem roten Punkt. Sie kann nichts
                      anklicken, nichts eintippen und nichts ändern.
                    </li>
                    <li>Was Sie gerade in ein Feld schreiben, sieht die Person nicht.</li>
                    <li>Es wird nichts gespeichert. Mit „Beenden“ hört das Mitschauen sofort auf.</li>
                    <li>Es kann nur eine Person mitschauen. Der Code gilt 10 Minuten.</li>
                    {weg === 'geraet' ? (
                      <li>Alles bleibt auf diesem Gerät. Es geht nichts über das Internet.</li>
                    ) : (
                      <li>
                        Der Bildschirm geht verschlüsselt über unseren Server. Den Schlüssel haben nur Sie und die
                        Person, die den Code scannt. Unser Server kann Ihren Bildschirm nicht lesen.
                      </li>
                    )}
                  </ul>
                  <div className="begleiter-knoepfe">
                    <button type="button" className="begleiter-taste begleiter-taste--haupt" onClick={starten}>
                      Ja, mitschauen erlauben
                    </button>
                    <button type="button" className="begleiter-taste" onClick={() => beenden('aus')}>
                      Nein, abbrechen
                    </button>
                  </div>
                </>
              )}

              {phase === 'wartet' && (
                <>
                  <h2 id="begleiter-titel">Code zeigen</h2>
                  {verbindungsart === 'geraet' ? (
                    <p>Öffnen Sie die Adresse in einem zweiten Fenster auf diesem Gerät. Ein Handy kann so nicht mitschauen.</p>
                  ) : (
                    <>
                      <p>Bitte halten Sie die Kamera des Handys der Person, die mitschauen soll, auf diesen Code.</p>
                      {NUR_LOKAL && (
                        <p className="begleiter-meldung" role="status">
                          Diese Seite läuft unter „{window.location.hostname}“. Ein Handy kann diese Adresse nicht öffnen.
                          Bitte öffnen Sie auf dem Laptop die https-Adresse im WLAN, die das Startskript anzeigt
                          (scripts/start-lokal.ps1), oder die Seite im Internet.
                        </p>
                      )}
                      {bild ? (
                        <img className="begleiter-qr" src={bild} width="280" height="280" alt="QR-Code zum Mitschauen" />
                      ) : (
                        <p className="begleiter-warten">Einen Moment bitte …</p>
                      )}
                    </>
                  )}
                  {code && (
                    <p className="begleiter-code" aria-label={`Code ${code.split('').join(' ')}`}>
                      {codeAnzeige(code)}
                    </p>
                  )}
                  <p className="begleiter-warten" role="status">
                    Wir warten auf die Person. Der Code gilt noch {minutenText(restMs)} Minuten.
                  </p>
                  {rueckfall && <p className="begleiter-meldung" role="status">{rueckfall}</p>}
                  <Diagnose art={verbindungsart} />
                  {verbindungsart === 'geraet' && !rueckfall && (
                    <p className="begleiter-warten">Nur auf diesem Gerät: Die Person öffnet die Adresse in einem zweiten Fenster.</p>
                  )}
                  {meldung && <p className="begleiter-meldung" role="alert">{meldung}</p>}
                  <div className="begleiter-knoepfe">
                    <button type="button" className="begleiter-taste" onClick={linkKopieren}>
                      {kopiert ? 'Adresse kopiert' : 'Adresse kopieren'}
                    </button>
                    <button type="button" className="begleiter-taste" onClick={() => beenden('aus')}>
                      Abbrechen
                    </button>
                  </div>
                </>
              )}

              {phase === 'abgelaufen' && (
                <>
                  <h2 id="begleiter-titel">Der Code ist abgelaufen</h2>
                  <p>Niemand hat sich innerhalb von 10 Minuten verbunden. Aus Sicherheitsgründen gilt der Code nicht mehr.</p>
                  <div className="begleiter-knoepfe">
                    <button type="button" className="begleiter-taste begleiter-taste--haupt" onClick={() => setPhase('einwilligung')}>
                      Neuen Code erstellen
                    </button>
                    <button type="button" className="begleiter-taste" onClick={() => beenden('aus')}>
                      Schließen
                    </button>
                  </div>
                </>
              )}

              {phase === 'fehler' && (
                <>
                  <h2 id="begleiter-titel">Das hat leider nicht geklappt</h2>
                  <p>Das Mitschauen konnte nicht gestartet werden. Bitte versuchen Sie es noch einmal.</p>
                  <div className="begleiter-knoepfe">
                    <button type="button" className="begleiter-taste begleiter-taste--haupt" onClick={() => setPhase('einwilligung')}>
                      Noch einmal versuchen
                    </button>
                    <button type="button" className="begleiter-taste" onClick={() => beenden('aus')}>
                      Schließen
                    </button>
                  </div>
                </>
              )}
            </dialog>
          )}

          {hinweisText && (
            <div className="begleiter-hinweis rr-block" role="status">
              {hinweisText}
            </div>
          )}

          {phase === 'aktiv' && (
            <>
              <div className="begleiter-rahmen rr-block" aria-hidden="true" />
              <div className="begleiter-leiste rr-block" role="status">
                <span className="begleiter-leiste__text">
                  <strong>Mitschauen aktiv.</strong>
                  <span className="begleiter-leiste__lang">Eine Person sieht Ihren Bildschirm. Sie kann nur zusehen und zeigen.</span>
                  <span className="begleiter-leiste__kurz">Eine Person sieht zu.</span>
                </span>
                <button type="button" className="begleiter-taste begleiter-taste--leiste" onClick={() => beenden('aus')}>
                  Beenden
                </button>
              </div>
              <canvas ref={leinwandRef} className="begleiter-laser rr-block" aria-hidden="true" />
            </>
          )}
        </>,
        document.body,
      )}
    </>
  )
}
