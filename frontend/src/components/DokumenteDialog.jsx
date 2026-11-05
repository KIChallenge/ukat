import { AlertCircle, FileText, FolderOpen, LoaderCircle, MessageSquarePlus, Paperclip, X } from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import { beschreibeFehler } from '../api.js'
import { datumText, ladeDokumente } from '../api/dokumente.js'
import './gedaechtnis.css'
import './dokumente.css'

// „Meine Dokumente“ im Kontomenü: alle Unterlagen, die dieses Konto im Chat angehängt hat. Der Lotse kennt sie in
// jedem Chat und durchsucht sie bei Bedarf. „Im Chat verwenden“ hängt ein Dokument an die nächste Nachricht an.
export default function DokumenteDialog({ konto, onClose, onVerwenden, onHochladen, gesperrt }) {
  const id = useId()
  const dialogRef = useRef(null)
  const [dokumente, setDokumente] = useState(null)
  const [fehler, setFehler] = useState('')

  useEffect(() => {
    dialogRef.current?.showModal()
    let aktuell = true
    ladeDokumente(konto.id)
      .then((liste) => aktuell && setDokumente(liste))
      .catch((error) => aktuell && setFehler(beschreibeFehler(error)))
    return () => {
      aktuell = false
    }
  }, [konto.id])

  return (
    <dialog ref={dialogRef} className="gedaechtnis-dialog" aria-labelledby={`${id}-titel`}
      onCancel={(event) => { event.preventDefault(); onClose() }} onClose={onClose}>
      <header className="gedaechtnis-kopf">
        <h2 id={`${id}-titel`}><FolderOpen aria-hidden="true" /> Meine Dokumente</h2>
        <button type="button" className="icon-knopf" aria-label="Schließen" title="Schließen" autoFocus onClick={onClose}>
          <X aria-hidden="true" />
        </button>
      </header>
      <div className="gedaechtnis-inhalt" aria-busy={dokumente === null && !fehler}>
        <p className="gedaechtnis-erklaerung">
          Dokumente, die Sie im Chat anhängen, werden hier gespeichert. Der Lotse kennt sie in allen Chats und
          durchsucht sie, wenn sie zu Ihrer Frage passen.
        </p>
        {dokumente === null && !fehler && (
          <p className="gedaechtnis-laden" role="status"><LoaderCircle aria-hidden="true" className="dreht" /> Dokumente werden geladen …</p>
        )}
        {fehler && <p className="gedaechtnis-fehler" role="alert">{fehler}</p>}
        {dokumente?.length === 0 && (
          <p className="dokumente-leer">Noch keine Dokumente. Hängen Sie im Chat mit der Büroklammer einen Befund,
            Entlassungsbrief oder Bescheid an.</p>
        )}
        {dokumente?.length > 0 && (
          <ul className="dokumente-liste">
            {dokumente.map((dokument) => (
              <li key={dokument.id} className="dokument-zeile">
                <span className="anhang__symbol" aria-hidden="true">
                  {dokument.status === 'fehler' ? <AlertCircle /> : <FileText />}
                </span>
                <span className="dokument-zeile__text">
                  <span className="dokument-zeile__name" title={dokument.name}>{dokument.name}</span>
                  <span className="dokument-zeile__info">
                    {[dokument.art,
                      dokument.datum ? `vom ${datumText(dokument.datum)}` : null,
                      dokument.status === 'fehler' ? 'nicht auswertbar'
                        : `${dokument.hinweise} ${dokument.hinweise === 1 ? 'Hinweis' : 'Hinweise'}`,
                      dokument.hochgeladen ? `hochgeladen am ${datumText(dokument.hochgeladen)}` : null,
                    ].filter(Boolean).join(' · ')}
                  </span>
                </span>
                {dokument.status === 'bereit' && (
                  <button type="button" className="knopf knopf--rahmen" disabled={gesperrt}
                    onClick={() => onVerwenden(dokument)}>
                    <MessageSquarePlus aria-hidden="true" /> Im Chat verwenden
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
        {!gesperrt && (
          <button type="button" className="knopf knopf--haupt dokumente-hochladen" onClick={onHochladen}>
            <Paperclip aria-hidden="true" /> Dokument anhängen
          </button>
        )}
      </div>
    </dialog>
  )
}
