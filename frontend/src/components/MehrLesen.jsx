import { useState } from 'react'
import { beschreibeFehler, darfWiederholen, leseMehr } from '../api.js'
import { lesbar } from '../text.js'

// „Mehr lesen“: lädt mit dem vom Server genannten Werkzeug weiteren Text nach und hängt ihn als Klartext an.
// Ohne Leser oder bei vollständigem Auszug gibt es keinen Knopf. Adressen zu Dateien werden nie selbst gebaut.
export default function MehrLesen({ fundstelle }) {
  const { lesen, vollstaendig, auszug } = fundstelle
  const [nachgeladen, setNachgeladen] = useState('') // Fenster schließen lückenlos an: ein Absatz, kein Satz wird zerrissen
  const [args, setArgs] = useState(lesen?.args ?? null) // erster Aufruf: genau die Argumente des Servers
  const [ersterAufruf, setErsterAufruf] = useState(true)
  const [zustand, setZustand] = useState({ status: 'bereit' }) // bereit | laedt | fertig | fehler

  if (!lesen || vollstaendig) return null

  async function laden() {
    if (zustand.status === 'laedt') return
    setZustand({ status: 'laedt' })
    try {
      const ergebnis = await leseMehr(lesen, args, ersterAufruf ? auszug : '')
      setErsterAufruf(false)
      const neu = nachgeladen + ergebnis.text
      setNachgeladen(neu)
      if (ergebnis.fertig) {
        setZustand({ status: 'fertig', nichtsMehr: neu.trim() === '' })
      } else {
        setArgs({ ...args, offset: ergebnis.naechsterOffset })
        setZustand({ status: 'bereit' })
      }
    } catch (error) {
      setZustand({ status: 'fehler', message: beschreibeFehler(error), wiederholbar: darfWiederholen(error) })
    }
  }

  const { status } = zustand
  const zeigeKnopf = status === 'bereit' || status === 'laedt' || (status === 'fehler' && zustand.wiederholbar)

  return (
    <>
      {nachgeladen.trim() !== '' && <p className="treffer__auszug">{lesbar(nachgeladen)}</p>}
      {status === 'fertig' && zustand.nichtsMehr && <p className="hinweis hinweis--eng">Kein weiterer Text verfügbar.</p>}
      {status === 'fehler' && (
        <p className="suche__fehler" role="alert">
          {zustand.message}
        </p>
      )}
      {zeigeKnopf && (
        <p className="nicht-drucken treffer__mehr">
          <button type="button" className="knopf--leise" disabled={status === 'laedt'} onClick={laden}>
            {status === 'laedt' ? 'Wird geladen …' : status === 'fehler' ? 'Erneut versuchen' : 'Mehr lesen'}
          </button>
        </p>
      )}
    </>
  )
}
