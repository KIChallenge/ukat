import { FileDown, LoaderCircle, Send, X } from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import { ladeGesendete, zeitpunktText } from '../api/dokumente.js'
import './gedaechtnis.css'
import './dokumente.css'

// „Gesendete Dokumente“ im Kontomenü: Anträge, die der Lotse im Chat mit „An … senden“ abgelegt hat, neueste zuerst.
// Die Liste wird bei jedem Öffnen neu geladen. Im Demo-Modus (aufgezeichnet) gibt es kein Backend: leere Liste.
export default function GesendeteDialog({ konto, demo, onClose }) {
  const id = useId()
  const dialogRef = useRef(null)
  const [dokumente, setDokumente] = useState(null)
  const [fehler, setFehler] = useState('')

  useEffect(() => {
    dialogRef.current?.showModal()
    if (demo) {
      setDokumente([])
      return undefined
    }
    let aktuell = true
    ladeGesendete(konto.id)
      .then((liste) => aktuell && setDokumente(liste))
      .catch(() => aktuell && setFehler('Gesendete Dokumente konnten nicht geladen werden.'))
    return () => {
      aktuell = false
    }
  }, [konto.id, demo])

  return (
    <dialog ref={dialogRef} className="gedaechtnis-dialog" aria-labelledby={`${id}-titel`}
      onCancel={(event) => { event.preventDefault(); onClose() }} onClose={onClose}>
      <header className="gedaechtnis-kopf">
        <h2 id={`${id}-titel`}><Send aria-hidden="true" /> Gesendete Dokumente</h2>
        <button type="button" className="icon-knopf" aria-label="Schließen" title="Schließen" autoFocus onClick={onClose}>
          <X aria-hidden="true" />
        </button>
      </header>
      <div className="gedaechtnis-inhalt" aria-busy={dokumente === null && !fehler}>
        <p className="gedaechtnis-erklaerung">Demo: In diesem Prototyp wird nichts wirklich an die Stelle übermittelt.</p>
        {dokumente === null && !fehler && (
          <p className="gedaechtnis-laden" role="status"><LoaderCircle aria-hidden="true" className="dreht" /> Dokumente werden geladen …</p>
        )}
        {fehler && <p className="gedaechtnis-fehler" role="alert">{fehler}</p>}
        {dokumente?.length === 0 && (
          <p className="dokumente-leer">Noch keine Dokumente gesendet. Wenn der Lotse einen Antrag fertig ausgefüllt hat,
            können Sie ihn mit „An … senden“ hier ablegen.</p>
        )}
        {dokumente?.length > 0 && (
          <ul className="dokumente-liste">
            {dokumente.map((dokument) => (
              <li key={dokument.id} className="dokument-zeile">
                <span className="anhang__symbol" aria-hidden="true"><Send /></span>
                <span className="dokument-zeile__text">
                  <span className="dokument-zeile__kopf">
                    <span className="dokument-zeile__name" title={dokument.titel}>{dokument.titel}</span>
                    <span className={`status-chip${dokument.statusArt === 'ok' ? ' status-chip--done' : ' gesendet-status--fehler'}`}>
                      {dokument.status}
                    </span>
                  </span>
                  <span className="dokument-zeile__info">
                    {[dokument.institution, dokument.empfaenger].filter(Boolean).join(' · ')}
                  </span>
                  <span className="dokument-zeile__info">
                    {[dokument.kanal, dokument.gesendetAm ? `gesendet am ${zeitpunktText(dokument.gesendetAm)}` : null]
                      .filter(Boolean).join(' · ')}
                  </span>
                </span>
                {dokument.pdfUrl && (
                  <a className="knopf knopf--rahmen" href={dokument.pdfUrl} target="_blank" rel="noopener noreferrer">
                    <FileDown aria-hidden="true" /> PDF-Entwurf
                  </a>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </dialog>
  )
}
