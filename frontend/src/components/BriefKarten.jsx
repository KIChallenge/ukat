import { medizinAnzahl, zaehle } from '../brief/antrag.js'
import { BriefText, EntwurfBanner, Summe, briefFelder } from './BriefAnsicht.jsx'
import Icon from './Icon.jsx'

// Zwei Karten im Gespräch: der Brief (kurz, mit Zählern) und der Antragsentwurf (eine Zeile „4 übernommen, 2 offen, …“).
// Beide werden aus dem gespeicherten Stand des Briefes gebaut und ändern sich, wenn Angaben ergänzt werden.

export function BriefKarte() {
  const anzahl = medizinAnzahl()
  return (
    <section className="brief-karte" aria-label="Brief">
      <p className="brief-karte__kopf">
        <Icon name="document" size={20} /> <strong>Beispielbrief, erfunden</strong>
      </p>
      <p className="brief-karte__zaehler">
        <Icon name="pause-hand" size={18} /> Bewusst nicht ausgewertet: {anzahl} {anzahl === 1 ? 'Abschnitt' : 'Abschnitte'}
      </p>
      <details className="aufklappen">
        <summary>Brief lesen</summary>
        <BriefText />
      </details>
    </section>
  )
}

export function AntragKarte({ brief, onAkteOeffnen }) {
  const felder = briefFelder(brief)
  const z = zaehle(felder)
  return (
    <section className="antrag-karte" aria-label="Antragsentwurf">
      <EntwurfBanner />
      <Summe felder={felder} />
      <p className="klein antrag-karte__hinweis">
        Jede Angabe aus dem Brief hat ihre Stelle im Brief als Quelle. Gesundheitsangaben und die Unterschrift fülle ich nie aus.
      </p>
      <button type="button" className="nur-klein knopf--leise" onClick={onAkteOeffnen}>
        Antrag ansehen{z.offen > 0 ? ` (${z.offen} offen)` : ''}
      </button>
    </section>
  )
}
