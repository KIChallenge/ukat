import { formatZeit } from '../gespraech/verlauf.js'
import AntwortAnzeige from './AntwortAnzeige.jsx'
import { AntragKarte, BriefKarte } from './BriefKarten.jsx'
import ErinnerungKarte from './ErinnerungKarte.jsx'
import GrenzeKarte from './GrenzeKarte.jsx'
import Icon from './Icon.jsx'
import WegKarte from './WegKarte.jsx'
import { AufgezeichnetChip } from './ModusChip.jsx'

// Eine Nachricht im Gespräch. Person rechts (blaugrüner Ton), Lotsin links (weiß, kleiner Avatar „L“), Systemschritte
// als kleine graue Zeile in der Mitte. Jede Nachricht trägt ihre Uhrzeit. Alles wird als Text gerendert, nie als HTML.
export default function Nachricht({ nachricht, brief, onQuellenSuche, onBeleg, onAkteOeffnen }) {
  const zeit = <time dateTime={nachricht.zeit}>{formatZeit(nachricht.zeit)}</time>

  if (nachricht.rolle === 'status') {
    return (
      <li className="msg msg--status">
        <span>{nachricht.text}</span> {zeit}
      </li>
    )
  }

  if (nachricht.rolle === 'user') {
    return (
      <li className="msg msg--user">
        <div className="blase blase--user">
          {nachricht.anhang === 'brief' && (
            <p className="blase__anhang">
              <Icon name="paperclip" size={18} /> Beispielbrief, erfunden
            </p>
          )}
          {nachricht.anhang !== 'brief' && <p className="blase__text">{nachricht.text}</p>}
          <p className="blase__zeit">{zeit}</p>
        </div>
      </li>
    )
  }

  return (
    <li className="msg msg--lotse">
      <span className="avatar" aria-hidden="true">
        L
      </span>
      <div className="blase blase--lotse">
        <span className="nur-lesen">Lotse: </span>
        {nachricht.text && <p className="blase__text">{nachricht.text}</p>}
        {nachricht.warum && (
          <p className="blase__warum">
            <strong>Warum ich das frage:</strong> {nachricht.warum}
          </p>
        )}
        {nachricht.karten.map((karte, index) => (
          <Karte key={index} karte={karte} brief={brief} onQuellenSuche={onQuellenSuche} onBeleg={onBeleg} onAkteOeffnen={onAkteOeffnen} />
        ))}
        <p className="blase__zeit">
          {nachricht.aufgezeichnet && <AufgezeichnetChip hinweis="Inhalt aus einer echten Antwort, Zeitablauf nachgestellt" />} {zeit}
        </p>
      </div>
    </li>
  )
}

function Karte({ karte, brief, onQuellenSuche, onBeleg, onAkteOeffnen }) {
  if (karte.art === 'antwort') {
    return <AntwortAnzeige daten={karte.daten} demo={false} aufgezeichnet={false} onQuellenSuche={onQuellenSuche} />
  }
  if (karte.art === 'weg') return <WegKarte karte={karte} onBeleg={onBeleg} />
  if (karte.art === 'grenze') return <GrenzeKarte grenze={karte.grenze} frage={karte.frage} />
  if (karte.art === 'brief') return <BriefKarte />
  if (karte.art === 'erinnerung') return <ErinnerungKarte />
  if (karte.art === 'antrag') return brief ? <AntragKarte brief={brief} onAkteOeffnen={onAkteOeffnen} /> : null
  if (karte.art === 'hinweis') return <p className="hinweis">{karte.text}</p>
  return null
}
