import { useEffect, useMemo, useRef, useState } from 'react'
import { BRIEF, FORMULAR_TITEL, ZUSTAND_TEXT, baueFelder, medizinAnzahl, wendeAntwortenAn, zaehle, zusammenfassung } from '../brief/antrag.js'
import Icon from './Icon.jsx'

// „Brief wird Antrag“ in der Akte: links oben der Brief (Serifenschrift, wörtliche Zitate), darunter der Antragsentwurf mit
// den echten Feldnamen. Der Brief ist ein ERFUNDENES Beispiel (Beispielablauf). Medizinische Abschnitte sind abgedunkelt und
// tragen nur die Marke „Bewusst nicht ausgewertet“ (gezählt, nie ausgewertet). Alles wird als Text gerendert.

const ZUSTAND_ICON = { ausgefuellt: 'check', bestaetigen: 'alert', fehlt: 'question', bleibt: 'pause-hand' }

export const beispielMarke = (
  <span className="abzeichen abzeichen--aufgezeichnet" title="Brief und Werte sind erfunden">
    Beispielablauf
  </span>
)

export function briefFelder(brief) {
  return wendeAntwortenAn(baueFelder(), brief?.antworten)
}

// Der Brief: Absätze mit Seite. gewaehlt = Absatz-ID, die gerade belegt wird (gelbe Hervorhebung).
export function BriefText({ gewaehlt = null }) {
  const anzahl = medizinAnzahl()
  return (
    <article className="brief" aria-label={BRIEF.titel}>
      <h3 className="brief__titel">
        {BRIEF.titel} {beispielMarke}
      </h3>
      <p className="brief__zaehler">
        <Icon name="pause-hand" size={18} /> Bewusst nicht ausgewertet: {anzahl} {anzahl === 1 ? 'Abschnitt' : 'Abschnitte'}
      </p>
      {BRIEF.absaetze.map((absatz) => {
        const klassen = ['brief__absatz', absatz.art === 'verwendet' ? 'brief__absatz--hell' : 'brief__absatz--grau']
        if (gewaehlt === absatz.id) klassen.push('brief__absatz--beleg')
        return (
          <p key={absatz.id} className={klassen.join(' ')} id={`brief-${absatz.id}`}>
            <span className="brief__seite">Seite {absatz.seite}</span>
            {absatz.art === 'medizin' && <span className="brief__marke"> · Bewusst nicht ausgewertet</span>}
            <br />
            {absatz.text}
          </p>
        )
      })}
    </article>
  )
}

// Die Zeilen des Antrags, eine nach der anderen eingeblendet (50 ms Abstand, nur mit CSS)
export function AntragZeilen({ felder, gewaehlt, onWahl }) {
  return (
    <ul className="antrag__liste">
      {felder.map((feld, index) => {
        const klickbar = Boolean(feld.beleg)
        const inhalt = (
          <>
            <span className="antrag__label">{feld.label}</span>
            <span className="antrag__wert">{feld.wert || (feld.zustand === 'fehlt' ? 'noch nicht angegeben' : 'bleibt leer')}</span>
            <span className="antrag__status">
              <Icon name={ZUSTAND_ICON[feld.zustand]} size={18} /> {ZUSTAND_TEXT[feld.zustand]}
              {feld.herkunft === 'user_stated' && ' · Ihre Angabe'}
              {klickbar && <span className="antrag__quelle"> · Ihr Brief, S. {feld.beleg.seite}</span>}
            </span>
            {feld.zustand === 'bleibt' && feld.grund && <span className="antrag__grund">{feld.grund}</span>}
            {feld.zustand === 'fehlt' && feld.frage?.text && <span className="antrag__grund">Frage im Gespräch: {feld.frage.text}</span>}
          </>
        )
        return (
          <li key={`${feld.id}-${feld.zustand}`} className={`antrag__feld antrag__feld--${feld.zustand}`} style={{ '--i': index }}>
            {klickbar ? (
              <button type="button" className="antrag__knopf" aria-pressed={gewaehlt === feld.id} onClick={() => onWahl(feld)}>
                {inhalt}
              </button>
            ) : (
              <div className="antrag__knopf antrag__knopf--ruhig">{inhalt}</div>
            )}
          </li>
        )
      })}
    </ul>
  )
}

export function Summe({ felder }) {
  const z = zaehle(felder)
  return (
    <p className="summe" aria-live="polite">
      <span className="summe__teil summe__teil--belegt">{z.uebernommen} übernommen</span>
      <span className="summe__teil summe__teil--offen">{z.offen} offen</span>
      <span className="summe__teil summe__teil--grenze">
        {z.bleiben} {z.bleiben === 1 ? 'bleibt' : 'bleiben'} bei Ihnen
      </span>
      <span className="nur-lesen">{zusammenfassung(felder)}</span>
    </p>
  )
}

export function EntwurfBanner() {
  return (
    <p className="entwurf-banner">
      <Icon name="form" size={18} /> Entwurf, nicht eingereicht {beispielMarke}
    </p>
  )
}

// Die ganze Ansicht in der Akte. onBeleg öffnet die Seitenleiste mit dem Zitat. onAnhaengen: Beispielbrief anhängen.
export default function BriefAnsicht({ brief, onBeleg, onAnhaengen }) {
  const felder = useMemo(() => briefFelder(brief), [brief])
  const [gewaehlt, setGewaehlt] = useState(null)
  const [gesehen, setGesehen] = useState(false) // erst wenn der Antrag im Bild ist, füllen sich die Felder
  const antragRef = useRef(null)
  const briefDa = !!brief
  const warDa = useRef(briefDa) // schon beim Laden vorhanden (nicht gerade angehängt)?

  // Antrag sichtbar? Dann starten die Felder. Ohne IntersectionObserver gilt er sofort als gesehen.
  useEffect(() => {
    const el = antragRef.current
    if (!briefDa || !el) return undefined
    if (typeof IntersectionObserver === 'undefined') {
      setGesehen(true)
      return undefined
    }
    const beobachter = new IntersectionObserver(
      (eintraege) => {
        if (eintraege.some((e) => e.isIntersecting)) {
          setGesehen(true)
          beobachter.disconnect()
        }
      },
      { threshold: 0.2 },
    )
    beobachter.observe(el)
    return () => beobachter.disconnect()
  }, [briefDa])

  // Frisch angehängt: nach einem Moment (der Brief dunkelt ab) zum Antrag gleiten
  useEffect(() => {
    if (!briefDa || warDa.current) return undefined
    const weich = !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    const timer = setTimeout(() => {
      // Nur die Akte scrollt (nicht die ganze Seite): zum Anfang des Antrags
      const el = antragRef.current
      const pane = el?.closest('.pane--akte')
      if (!el || !pane) return
      const oben = pane.scrollTop + el.getBoundingClientRect().top - pane.getBoundingClientRect().top - 8
      pane.scrollTo({ top: oben, behavior: weich ? 'smooth' : 'instant' })
    }, 1100)
    return () => clearTimeout(timer)
  }, [briefDa])

  if (!brief) {
    return (
      <section aria-labelledby="brief-leer">
        <h2 id="brief-leer" className="akte__titel">
          Brief und Antrag
        </h2>
        <p>Noch kein Brief. Hängen Sie den Beispielbrief an (Büroklammer unten im Gespräch). Daraus bereite ich einen Antragsentwurf vor.</p>
        <p className="hinweis hinweis--eng">Der Brief ist erfunden. Eigene Briefe lassen sich in dieser Version nicht anhängen.</p>
        <button type="button" onClick={onAnhaengen}>
          Beispielbrief anhängen
        </button>
      </section>
    )
  }

  const gewaehltesFeld = felder.find((f) => f.id === gewaehlt)

  function waehle(feld) {
    setGewaehlt(feld.id)
    onBeleg?.({
      art: 'brief',
      titel: '',
      links: true, // die Seitenleiste öffnet links, damit der Brief mit der Hervorhebung sichtbar bleibt
      zitat: `Ihr Brief, S. ${feld.beleg.seite}`,
      text: feld.beleg.zitat,
      stand: null,
      lesen: null,
    })
  }

  return (
    <section aria-labelledby="brief-titel">
      <h2 id="brief-titel" className="akte__titel">
        Vom Brief zum Antrag
      </h2>
      <BriefText gewaehlt={gewaehltesFeld?.beleg?.absatz ?? null} />
      <article ref={antragRef} className={`antrag${gesehen ? '' : ' antrag--wartet'}`} aria-label={FORMULAR_TITEL}>
        <h3>{FORMULAR_TITEL}</h3>
        <EntwurfBanner />
        <Summe felder={felder} />
        <AntragZeilen felder={felder} gewaehlt={gewaehlt} onWahl={waehle} />
        <p className="hinweis hinweis--eng">
          Ich übernehme nur, was ausdrücklich im Brief steht, und keine Diagnosen. Ein Entwurf ist kein Antrag: Prüfen,
          unterschreiben und einreichen müssen Sie selbst.
        </p>
      </article>
    </section>
  )
}
