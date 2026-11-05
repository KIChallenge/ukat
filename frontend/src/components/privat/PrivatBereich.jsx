import { FileText, FolderOpen, LockKeyhole, X } from 'lucide-react'
import { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react'
import { API_BASE, createPrivateApi } from '../../api/private.js'
import { mitSitzungsToken, sitzungFuer } from '../../api/sitzung.js'
import Dokumente from './Dokumente.jsx'
import FormularEditor from './FormularEditor.jsx'
import './privat.css'

export default function PrivatBereich({ owner, initialTab = 'documents', onClose }) {
  const [tab, setTab] = useState(initialTab === 'forms' ? 'forms' : 'documents')
  const [formsBesucht, setFormsBesucht] = useState(initialTab === 'forms')
  const [phase, setPhase] = useState('loading')
  const [fehler, setFehler] = useState('')
  const [arbeiten, setArbeiten] = useState({ documents: false, forms: false })
  const [facts, setFacts] = useState([])
  const dialogRef = useRef(null)
  const aktivRef = useRef(true)
  const ownerRef = useRef(owner)
  ownerRef.current = owner
  const id = useId()
  const busy = arbeiten.documents || arbeiten.forms
  const dokumentBusy = useCallback((value) => setArbeiten((previous) => ({ ...previous, documents: value })), [])
  const formularBusy = useCallback((value) => setArbeiten((previous) => ({ ...previous, forms: value })), [])
  const onFactsChange = useCallback((documentId, entries) => {
    setFacts((previous) => [...previous.filter((fact) => fact.document_id !== documentId), ...entries])
  }, [])

  const api = useMemo(() => {
    const raw = createPrivateApi({ base: API_BASE,
      withToken: (send) => mitSitzungsToken(send, { erneuernBei401: false }) })
    return Object.fromEntries(Object.entries(raw).map(([name, method]) => [name, async (...args) => {
      try { return await method(...args) } catch (error) {
        if (error?.status === 401 && aktivRef.current && ownerRef.current === owner) {
          setPhase('expired')
          setFacts([])
          setArbeiten({ documents: false, forms: false })
        }
        throw error
      }
    }]))
  }, [owner])

  useEffect(() => {
    aktivRef.current = true
    const dialog = dialogRef.current
    const returnFocus = document.activeElement
    if (!dialog.open) dialog.showModal()
    return () => {
      aktivRef.current = false
      dialog.close()
      if (returnFocus instanceof HTMLElement && returnFocus.isConnected) returnFocus.focus()
    }
  }, [])

  useEffect(() => {
    let current = true
    setPhase('loading')
    setFehler('')
    setFacts([])
    setArbeiten({ documents: false, forms: false })
    sitzungFuer(owner, { pruefen: true }).then(() => {
      if (current) setPhase('ready')
    }).catch((error) => {
      if (!current) return
      setPhase(error?.status === 401 ? 'expired' : 'error')
      setFehler(error?.status === 404
        ? 'Dokumente und Formularentwürfe sind derzeit nicht verfügbar.'
        : 'Die Sitzung konnte nicht geöffnet werden. Bitte schließen Sie dieses Fenster und versuchen Sie es erneut.')
    })
    return () => { current = false }
  }, [owner])

  function waehleTab(value) {
    if (busy) return
    setTab(value)
    if (value === 'forms') setFormsBesucht(true)
  }

  function tabTasten(event) {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key) || busy) return
    event.preventDefault()
    const next = event.key === 'Home' ? 'documents' : event.key === 'End' ? 'forms'
      : tab === 'documents' ? 'forms' : 'documents'
    waehleTab(next)
    document.getElementById(`${id}-tab-${next}`)?.focus()
  }

  const sperre = busy || phase === 'loading'
  return (
    <dialog ref={dialogRef} className="privat-dialog" aria-labelledby={`${id}-titel`}
      onCancel={(event) => { event.preventDefault(); if (!sperre) onClose() }}>
      <header className="privat-kopf">
        <div>
          <p className="privat-kicker"><LockKeyhole aria-hidden="true" /> Ihr Arbeitsbereich</p>
          <h2 id={`${id}-titel`}>Dokumente & Formulare</h2>
        </div>
        <button type="button" className="icon-knopf" aria-label="Arbeitsbereich schließen" title="Schließen"
          autoFocus disabled={sperre} onClick={onClose}><X aria-hidden="true" /></button>
      </header>
      <div className="privat-tabs" role="tablist" aria-label="Arbeitsbereich">
        {[['documents', 'Dokumente', FolderOpen], ['forms', 'Formulare', FileText]].map(([value, label, Icon]) => (
          <button key={value} type="button" role="tab" id={`${id}-tab-${value}`}
            aria-controls={`${id}-panel-${value}`} aria-selected={tab === value}
            tabIndex={tab === value ? 0 : -1} disabled={sperre}
            onKeyDown={tabTasten} onClick={() => waehleTab(value)}>
            <Icon aria-hidden="true" />{label}
          </button>
        ))}
      </div>
      <div className="privat-inhalt" aria-busy={phase === 'loading' || busy}>
        {phase === 'loading' && <p className="privat-laden" role="status">Arbeitsbereich wird geöffnet …</p>}
        {phase === 'error' && <p className="privat-meldung privat-meldung--fehler" role="alert">{fehler}</p>}
        {phase === 'expired' && <div className="privat-meldung privat-meldung--fehler" role="alert">
          <strong>Ihre Sitzung ist abgelaufen.</strong>
          <p>Bitte schließen Sie den Arbeitsbereich und öffnen Sie ihn erneut. Dokumente und PDF-Entwürfe aus der vorherigen Sitzung sind hier nicht mehr verfügbar.</p>
        </div>}
        {phase === 'ready' && <>
          <section role="tabpanel" id={`${id}-panel-documents`} aria-labelledby={`${id}-tab-documents`}
            hidden={tab !== 'documents'} tabIndex={0}>
            <Dokumente api={api} onFactsChange={onFactsChange} onBusyChange={dokumentBusy} />
          </section>
          <section role="tabpanel" id={`${id}-panel-forms`} aria-labelledby={`${id}-tab-forms`}
            hidden={tab !== 'forms'} tabIndex={0}>
            {formsBesucht && <FormularEditor api={api} facts={facts} onBusyChange={formularBusy} />}
          </section>
        </>}
      </div>
      <footer className="privat-fuss">Dokumente und PDF-Entwürfe bleiben bis zu 24 Stunden in dieser Demo-Sitzung. Es wird nichts eingereicht.</footer>
    </dialog>
  )
}
