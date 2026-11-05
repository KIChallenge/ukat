import { CheckCircle2, FileText, RefreshCw, Upload } from 'lucide-react'
import { useCallback, useEffect, useId, useRef, useState } from 'react'

const MAX_BYTES = 15 * 1024 * 1024
const STATUS = { ready: 'Auswertung bereit', pending: 'Wird verarbeitet', failed: 'Auswertung fehlgeschlagen', unsupported: 'Nicht auswertbar' }
const IDENTITY_LABELS = {
  'person.given_name': 'Vorname', 'person.family_name': 'Familienname', 'person.title': 'Titel',
  'person.former_names': 'Frühere Namen', 'person.birth_date': 'Geburtsdatum', 'person.sex': 'Geschlecht',
  'person.svnr': 'Sozialversicherungsnummer', 'person.citizenship': 'Staatsbürgerschaft',
  'person.birth_country': 'Geburtsland', 'person.marital_status': 'Familienstand',
  'person.marital_status_since': 'Familienstand seit', 'person.phone': 'Telefonnummer', 'person.email': 'E-Mail-Adresse',
  'address.street': 'Straße', 'address.house_number': 'Hausnummer', 'address.stair': 'Stiege',
  'address.door': 'Türnummer', 'address.postal_code': 'Postleitzahl', 'address.city': 'Ort', 'address.country': 'Land',
  'insurance.health_insurer': 'Krankenversicherung', 'insurance.pension_insurer': 'Pensionsversicherung',
  'insurance.employer': 'Arbeitgeber', 'care.pflegegeld_level': 'Pflegegeldstufe',
  'care.pflegegeld_authority': 'Pflegegeldstelle', 'care.uses_wheelchair': 'Rollstuhlnutzung',
  'bank.account_holder': 'Kontoinhaberin oder Kontoinhaber', 'bank.iban': 'IBAN', 'fsw.customer_number': 'FSW-Kundennummer',
}
const CATEGORY_LABELS = {
  rehabilitation: 'Rehabilitation', kur: 'Kur', pflegegeld: 'Pflegegeld', mobile_pflege: 'Mobile Pflege',
  hauskrankenpflege: 'Hauskrankenpflege', hausarzt_kontrolle: 'Hausärztliche Kontrolle',
  facharzt_kontrolle: 'Fachärztliche Kontrolle', behandlungstermine: 'Behandlungstermine',
  ernaehrungsberatung: 'Ernährungsberatung', heilbehelf_hilfsmittel: 'Heilbehelfe und Hilfsmittel',
  krankentransport: 'Krankentransport', fahrtkosten: 'Fahrtkosten', rezeptgebuehrenbefreiung: 'Rezeptgebührenbefreiung',
  sozialberatung: 'Sozialberatung', wohnraum_sicherheit: 'Sicherheit im Wohnraum',
  psychosoziale_unterstuetzung: 'Psychosoziale Unterstützung', sonstiges: 'Weiterer Schritt',
}
const FACT_STATUS = { zu_pruefen: 'laut Dokument zu prüfen', empfohlen: 'laut Dokument empfohlen',
  geplant: 'laut Dokument geplant', organisiert: 'laut Dokument organisiert' }
const AREA_LABELS = { koerperpflege: 'Körperpflege', haushalt: 'Haushalt', einkauf: 'Einkaufen',
  essen: 'Essen', mobilitaet: 'Mobilität', medikamente: 'Medikamenteneinnahme', organisation: 'Organisation',
  transport: 'Transport', sonstiges: 'Alltag' }

function humanDate(value) {
  return /^\d{4}-\d{2}-\d{2}$/.test(String(value)) ? String(value).split('-').reverse().join('.') : String(value)
}

function factTitle(fact) {
  if (fact.type === 'identity') return IDENTITY_LABELS[fact.key] ?? 'Persönliche Angabe'
  if (fact.type === 'recommendation' || fact.type === 'open_task') {
    const category = CATEGORY_LABELS[fact.category] ?? (fact.type === 'open_task' ? 'Offener Schritt' : 'Empfehlung im Dokument')
    return FACT_STATUS[fact.status] ? `${category} – ${FACT_STATUS[fact.status]}` : category
  }
  if (fact.type === 'support_need') return `Unterstützungsbedarf: ${AREA_LABELS[fact.area] ?? 'Alltag'}`
  if (fact.type === 'vaccination_entry') return fact.date ? `Impfeintrag vom ${humanDate(fact.date)}` : 'Impfeintrag im Dokument'
  if (fact.type === 'appointment') return fact.date ? `Termin am ${humanDate(fact.date)}` : 'Termin im Dokument'
  return fact.summary || 'Erkannte Angabe'
}

function factValue(fact) {
  if (typeof fact.value === 'boolean') return fact.value ? 'Ja' : 'Nein'
  if (['person.birth_date', 'person.marital_status_since'].includes(fact.key)) return humanDate(fact.value)
  if (fact.key === 'person.sex') return { female: 'weiblich', male: 'männlich', diverse: 'divers', not_stated: 'keine Angabe' }[fact.value] ?? String(fact.value)
  return String(fact.value)
}

function fileProblem(file) {
  if (!file) return 'Bitte wählen Sie zuerst ein Dokument aus.'
  const allowed = ['application/pdf', 'image/jpeg', 'image/png'].includes(file.type)
    || (!file.type && /\.(pdf|jpe?g|png)$/i.test(file.name))
  if (!allowed) return 'Bitte wählen Sie eine PDF-, JPEG- oder PNG-Datei.'
  if (!file.size) return 'Diese Datei ist leer. Bitte wählen Sie ein anderes Dokument.'
  if (file.size > MAX_BYTES) return 'Diese Datei ist größer als 15 MiB. Bitte wählen Sie eine kleinere Datei.'
  return ''
}

function errorText(error) {
  if (error?.status === 401) return 'Die Sitzung ist abgelaufen. Bitte öffnen Sie den Arbeitsbereich erneut.'
  if (error?.status === 403) return 'Die Sitzung konnte nicht bestätigt werden. Bitte öffnen Sie den Arbeitsbereich erneut.'
  if (error?.status === 413) return 'Die Datei ist größer als 15 MiB.'
  if (error?.status === 415) return 'Dieses Dokument lässt sich nicht auswerten. Bitte verwenden Sie eine lesbare PDF-, JPEG- oder PNG-Datei mit höchstens 30 Seiten.'
  if (error?.status === 409) return 'Das Dokument wird noch verarbeitet. Bitte aktualisieren Sie die Liste in einem Moment.'
  if (error?.status === 404) return 'Dieses Dokument ist nicht mehr verfügbar. Es wurde möglicherweise gelöscht oder ist abgelaufen.'
  if (error?.status === 429) return 'Es sind gerade zu viele Anfragen offen. Bitte versuchen Sie es in einer Minute erneut.'
  if (error?.name === 'TimeoutError') return 'Die Verarbeitung dauert länger. Die Dokumentliste wird abgeglichen; bitte laden Sie dieselbe Datei nicht sofort erneut hoch.'
  return 'Die Anfrage konnte nicht abgeschlossen werden. Bitte prüfen Sie die Verbindung und versuchen Sie es erneut.'
}

export default function Dokumente({ api, onFactsChange, onBusyChange }) {
  const [documents, setDocuments] = useState([])
  const [file, setFile] = useState(null)
  const [ack, setAck] = useState(false)
  const [busy, setBusy] = useState(false)
  const [busyText, setBusyText] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [results, setResults] = useState({})
  const [offen, setOffen] = useState(null)
  const [geladen, setGeladen] = useState(false)
  const inputRef = useRef(null)
  const activeRef = useRef(false)
  const runningRef = useRef(false)
  const controllerRef = useRef(null)
  const documentsRef = useRef([])
  const id = useId()

  const ladeListe = useCallback(async (signal) => {
    const result = await api.listDocuments({ signal })
    if (!Array.isArray(result?.documents)) throw new Error('invalid response')
    if (!signal.aborted && activeRef.current) {
      const existingIds = new Set(result.documents.map((document) => document.document_id))
      for (const document of documentsRef.current) {
        if (!existingIds.has(document.document_id)) onFactsChange(document.document_id, [])
      }
      documentsRef.current = result.documents
      setResults((previous) => Object.fromEntries(Object.entries(previous).filter(([key]) => existingIds.has(key))))
      setDocuments(result.documents)
      setGeladen(true)
    }
    return result.documents
  }, [api, onFactsChange])

  useEffect(() => {
    activeRef.current = true
    const controller = new AbortController()
    controllerRef.current = controller
    runningRef.current = true
    setBusy(true)
    setBusyText('Dokumente werden geladen …')
    onBusyChange(true)
    ladeListe(controller.signal).catch((problem) => {
      if (!controller.signal.aborted && activeRef.current) setError(errorText(problem))
    }).finally(() => {
      if (controllerRef.current === controller && activeRef.current) {
        runningRef.current = false
        setBusy(false)
        onBusyChange(false)
      }
    })
    return () => {
      activeRef.current = false
      controller.abort()
      controllerRef.current?.abort()
      runningRef.current = false
      onBusyChange(false)
    }
  }, [ladeListe, onBusyChange])

  async function aktion(text, operation, { reconcile = false } = {}) {
    if (runningRef.current) return
    runningRef.current = true
    const controller = new AbortController()
    controllerRef.current = controller
    setBusy(true)
    setBusyText(text)
    setError('')
    setNotice('')
    onBusyChange(true)
    try {
      await operation(controller.signal)
    } catch (problem) {
      if (controller.signal.aborted || !activeRef.current) return
      setError(errorText(problem))
      // A timeout/network failure can happen after the server stored the upload.
      // Reconcile the list instead of silently sending the same file again.
      if (reconcile && ![401, 403, 413, 415].includes(problem?.status)) {
        try { await ladeListe(controller.signal) } catch { /* Keep the original, actionable error. */ }
      }
    } finally {
      if (controllerRef.current === controller && activeRef.current) {
        runningRef.current = false
        setBusy(false)
        onBusyChange(false)
      }
    }
  }

  async function auswerten(document, signal) {
    const result = await api.extractFacts(document.document_id, { signal })
    if (!Array.isArray(result?.facts)) throw new Error('invalid response')
    if (signal.aborted || !activeRef.current) return
    setResults((previous) => ({ ...previous, [document.document_id]: result }))
    setOffen(document.document_id)
    onFactsChange(document.document_id, result.facts.map((fact) => ({ ...fact,
      document_id: document.document_id, filename: document.filename,
      ...(document.person_id ? { person_id: document.person_id } : {}) })))
  }

  function hochladen(event) {
    event.preventDefault()
    const problem = fileProblem(file)
    if (problem) { setError(problem); return }
    if (!ack) { setError('Bitte bestätigen Sie, dass Sie ausschließlich fiktive Beispieldaten verwenden.'); return }
    aktion('Dokument wird hochgeladen und ausgewertet …', async (signal) => {
      const uploaded = await api.uploadDocument(file, { signal })
      if (signal.aborted || !activeRef.current) return
      if (!uploaded?.document_id) throw new Error('invalid response')
      setFile(null)
      if (inputRef.current) inputRef.current.value = ''
      await ladeListe(signal)
      if (uploaded.extraction_status === 'ready') {
        setNotice('Dokument hochgeladen. Bitte prüfen Sie die erkannten Angaben und ihre Belege.')
        await auswerten(uploaded, signal)
      } else if (uploaded.extraction_status === 'pending') {
        setNotice('Dokument hochgeladen. Die Verarbeitung läuft noch; bitte aktualisieren Sie die Liste in einem Moment.')
      } else if (uploaded.extraction_status === 'unsupported') {
        setError('Das Dokument wurde gespeichert, konnte aber nicht ausgewertet werden. Bitte verwenden Sie ein lesbares Dokument mit höchstens 30 Seiten.')
      } else {
        setError('Das Dokument wurde gespeichert, die Auswertung ist jedoch fehlgeschlagen. Sie können eine andere Datei auswählen.')
      }
    }, { reconcile: true })
  }

  return (
    <div className="privat-dokumente">
      <div className="privat-einstieg"><h3>Unterlagen prüfen, Angaben übernehmen</h3>
        <p>Laden Sie ein Beispieldokument hoch und prüfen Sie die erkannten Angaben. Im Formular übernehmen Sie passende Werte anschließend einzeln.</p></div>
      <form className="privat-upload" onSubmit={hochladen}>
        <label className="privat-dateiwahl" htmlFor={`${id}-datei`}>
          <span className="privat-upload-symbol"><Upload aria-hidden="true" /></span>
          <span><strong>Dokument auswählen</strong><small>PDF, JPEG oder PNG · bis 15 MiB · höchstens 30 Seiten</small></span>
        </label>
        <input ref={inputRef} id={`${id}-datei`} type="file" accept="application/pdf,image/jpeg,image/png,.pdf,.jpg,.jpeg,.png"
          disabled={busy} onChange={(event) => {
            const selected = event.target.files?.[0] ?? null
            setFile(selected)
            setError(selected ? fileProblem(selected) : '')
            setNotice('')
          }} />
        {file && <p className="privat-dateiname"><FileText aria-hidden="true" /><span>{file.name}</span><small>{file.size < 1024 * 1024 ? `${Math.max(1, Math.ceil(file.size / 1024))} KiB` : `${(file.size / 1024 / 1024).toFixed(1)} MiB`}</small></p>}
        <label className="privat-checkbox"><input type="checkbox" checked={ack} disabled={busy}
          onChange={(event) => setAck(event.target.checked)} />
          <span>Ich verwende ausschließlich fiktive Beispieldaten.</span></label>
        <button type="submit" className="knopf knopf--haupt" disabled={busy || !file || !ack || Boolean(fileProblem(file))}>
          <Upload aria-hidden="true" />Hochladen & auswerten
        </button>
      </form>
      {busy && <p className="privat-laden" role="status">{busyText}</p>}
      {error && <p className="privat-meldung privat-meldung--fehler" role="alert">{error}</p>}
      {notice && <p className="privat-meldung privat-meldung--ok" role="status"><CheckCircle2 aria-hidden="true" />{notice}</p>}
      <div className="privat-abschnittskopf"><h3>Dokumente dieser Sitzung</h3>
        <button type="button" className="knopf knopf--text" disabled={busy}
          onClick={() => aktion('Dokumentliste wird aktualisiert …', ladeListe)}><RefreshCw aria-hidden="true" />Aktualisieren</button></div>
      {geladen && !documents.length && <div className="privat-leer"><FileText aria-hidden="true" /><p>Hier liegen noch keine Dokumente.</p><small>Nach dem Hochladen finden Sie Ihre Unterlagen und die erkannten Angaben an dieser Stelle.</small></div>}
      <ul className="privat-dokumentliste">
        {documents.map((document) => <li key={document.document_id} className="privat-dokument">
          <div className="privat-dokument__kopf"><FileText aria-hidden="true" />
            <div><h4>{document.filename}</h4><p>{document.page_count} {document.page_count === 1 ? 'Seite' : 'Seiten'}
              <span className={`privat-status privat-status--${document.extraction_status}`}>{STATUS[document.extraction_status] ?? 'Status unbekannt'}</span></p></div>
          </div>
          {document.extraction_status === 'ready' && <button type="button" className="knopf knopf--rahmen" disabled={busy}
            aria-expanded={offen === document.document_id} aria-controls={`${id}-${document.document_id}`}
            onClick={() => {
              if (results[document.document_id]) setOffen((previous) => previous === document.document_id ? null : document.document_id)
              else aktion('Erkannte Angaben werden geladen …', (signal) => auswerten(document, signal))
            }}>{offen === document.document_id ? 'Angaben einklappen' : 'Erkannte Angaben ansehen'}</button>}
          {document.extraction_status === 'pending' && <p className="privat-hinweis">Die Auswertung läuft noch. Aktualisieren Sie die Liste in einem Moment.</p>}
          {['failed', 'unsupported'].includes(document.extraction_status) && <p className="privat-hinweis">Dieses Dokument konnte nicht ausgewertet werden. Verwenden Sie bei Bedarf eine andere lesbare Datei.</p>}
          {offen === document.document_id && results[document.document_id] && <div id={`${id}-${document.document_id}`}>
            <ErkannteAngaben result={results[document.document_id]} />
          </div>}
        </li>)}
      </ul>
    </div>
  )
}

function ErkannteAngaben({ result }) {
  return <div className="privat-fakten">
    {result.truncated && <p className="privat-meldung privat-meldung--warn">Die Auswertung ist gekürzt. Es werden möglicherweise nicht alle erkannten Angaben angezeigt.</p>}
    {result.medical_content_excluded && <p className="privat-hinweis">Diagnosen, Befunde und Medikamente werden nicht als Formularvorschläge übernommen.</p>}
    {!result.facts.length && <p className="privat-leer-text">In diesem Dokument wurden keine passenden Angaben erkannt. Sie können das Formular trotzdem selbst ausfüllen.</p>}
    {result.facts.map((fact, index) => <article key={fact.fact_id ?? index} className="privat-fakt">
      <h5>{factTitle(fact)}</h5>
      {fact.value !== undefined && <p className="privat-fakt__wert">{factValue(fact)}</p>}
      {fact.evidence && <div className="privat-beleg"><span>Beleg · Seite {fact.evidence.page}</span><blockquote>{fact.evidence.quote}</blockquote></div>}
    </article>)}
  </div>
}
