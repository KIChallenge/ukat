import { useEffect, useId, useRef, useState } from 'react'
import { buildValues, identitySuggestions, isEditable, normalizeFieldValue, validateInputs } from '../../forms/model.js'
import FormularFeld, { asInputValue, displayFieldValue, fieldLabel, hasInput } from './FormularFeld.jsx'
import EntwurfErgebnis from './EntwurfErgebnis.jsx'
import './formulare.css'

const ROLES = { applicant: 'Antragstellende Person', representative: 'Vertretende Person', physician: 'Ärztin oder Arzt', institution: 'Zuständige Stelle' }
const list = (value) => Array.isArray(value) ? value : []
const errorText = (error) => error?.name === 'TimeoutError' ? 'Die Anfrage hat zu lange gedauert. Ihre Eingaben bleiben erhalten. Bitte versuchen Sie es erneut.'
  : error?.message || 'Die Anfrage konnte nicht abgeschlossen werden. Bitte versuchen Sie es erneut.'

export default function FormularEditor({ api, facts = [], onBusyChange }) {
  const id = useId()
  const [forms, setForms] = useState([])
  const [formId, setFormId] = useState('')
  const [summary, setSummary] = useState(null)
  const [sections, setSections] = useState([])
  const [inputs, setInputs] = useState({})
  const [representative, setRepresentative] = useState(false)
  const [applicantAcknowledged, setApplicantAcknowledged] = useState(false)
  const [confirmed, setConfirmed] = useState(false)
  const [draft, setDraft] = useState(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})
  const rootRef = useRef(null)
  const errorRef = useRef(null)
  const resultRef = useRef(null)
  const mounted = useRef(false)
  const request = useRef({ id: 0, controller: null })
  const revision = useRef(0)
  const busyRef = useRef(false)
  const notifyBusy = useRef(onBusyChange)
  notifyBusy.current = onBusyChange

  const allFields = sections.flatMap((section) => list(section.fields))
  const activeFields = allFields.filter((field) => isEditable(field) && (field.subject !== 'representative' || representative))
  const suggestions = identitySuggestions(activeFields, facts)
  const review = activeFields.filter((field) => hasInput(inputs[field.field_id])).map((field) => {
    // Review the exact serialized value; invalid input stays visible until corrected.
    let value = inputs[field.field_id]
    try { value = normalizeFieldValue(field, value) } catch { /* Validation below blocks confirmation. */ }
    return { field, value }
  })
  const representativeMissing = activeFields.filter((field) => field.subject === 'representative' && field.required && !hasInput(inputs[field.field_id]))
    .map((field) => ({ field_id: field.field_id, label: fieldLabel(field), ask: 'Bitte prüfen Sie diese Pflichtangabe zur vertretenden Person.' }))
  const hasRepresentative = sections.some((section) => section.subject === 'representative') || allFields.some((field) => field.subject === 'representative')
  const hasSuggestions = Object.values(suggestions).some((items) => items.some((fact) => fact.evidence?.quote && Number.isInteger(fact.evidence?.page)))

  function start(kind) {
    request.current.controller?.abort()
    const operation = { id: request.current.id + 1, controller: new AbortController() }
    request.current = operation
    busyRef.current = true
    setBusy(kind)
    setError('')
    notifyBusy.current?.(true)
    return operation
  }

  function current(operation) {
    return mounted.current && request.current.id === operation.id && !operation.controller.signal.aborted
  }

  function finish(operation) {
    if (!mounted.current || request.current.id !== operation.id) return
    busyRef.current = false
    setBusy('')
    notifyBusy.current?.(false)
  }

  function invalidate() {
    revision.current += 1
    setConfirmed(false)
    setDraft(null)
    setError('')
  }

  function resetForm() {
    invalidate()
    setInputs({})
    setFieldErrors({})
    setSummary(null)
    setSections([])
    setRepresentative(false)
    setApplicantAcknowledged(false)
  }

  async function fetchForm(selected, operation) {
    const nextSummary = await api.getForm(selected, { signal: operation.controller.signal })
    const nextSections = await api.loadFormFields(nextSummary, { signal: operation.controller.signal })
    if (!current(operation)) return
    setSummary(nextSummary)
    setSections(nextSections)
  }

  useEffect(() => {
    mounted.current = true
    const operation = start('laden')
    resetForm()
    setForms([])
    setFormId('')
    async function load() {
      try {
        const result = await api.listForms({}, { signal: operation.controller.signal })
        if (!Array.isArray(result?.forms) || result.forms.some((form) => !form?.form_id || !form?.title)) throw new Error('Die Formularliste konnte nicht gelesen werden.')
        if (!current(operation)) return
        setForms(result.forms)
        const selected = result.forms.find((form) => form.form_id === 'pva_pflegegeld')?.form_id ?? result.forms[0]?.form_id ?? ''
        setFormId(selected)
        if (selected) await fetchForm(selected, operation)
      } catch (failure) {
        if (current(operation)) setError(errorText(failure))
      } finally { finish(operation) }
    }
    load()
    return () => {
      mounted.current = false
      request.current.controller?.abort()
      request.current.id += 1
      busyRef.current = false
      notifyBusy.current?.(false)
    }
    // The panel owner supplies one stable API object for the current chat.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api])

  useEffect(() => { if (error) errorRef.current?.focus() }, [error])
  useEffect(() => { if (draft) resultRef.current?.focus() }, [draft])

  async function chooseForm(selected) {
    if (busyRef.current) return
    resetForm()
    setFormId(selected)
    const operation = start('laden')
    try { await fetchForm(selected, operation) }
    catch (failure) { if (current(operation)) setError(errorText(failure)) }
    finally { finish(operation) }
  }

  function change(fieldId, value) {
    if (busyRef.current) return
    invalidate()
    setInputs((previous) => ({ ...previous, [fieldId]: value }))
    setFieldErrors((previous) => { const next = { ...previous }; delete next[fieldId]; return next })
  }

  function focusField(fieldId) {
    const node = [...(rootRef.current?.querySelectorAll('[data-field-id]') ?? [])].find((element) => element.dataset.fieldId === fieldId)
    const section = node?.closest('details.formular-abschnitt')
    if (section) section.open = true
    requestAnimationFrame(() => {
      if (!mounted.current) return
      node?.querySelector('input,select,textarea')?.focus()
      node?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
    })
  }

  function adopt(fieldId, value) {
    const field = activeFields.find((entry) => entry.field_id === fieldId)
    if (!field || busyRef.current) return
    change(fieldId, asInputValue(field, value))
    focusField(fieldId)
  }

  function representativeChange(enabled) {
    if (busyRef.current) return
    invalidate()
    setRepresentative(enabled)
    if (!enabled) {
      const otherFields = new Set(allFields.filter((field) => field.subject === 'representative').map((field) => field.field_id))
      setInputs((previous) => Object.fromEntries(Object.entries(previous).filter(([fieldId]) => !otherFields.has(fieldId))))
      setFieldErrors((previous) => Object.fromEntries(Object.entries(previous).filter(([fieldId]) => !otherFields.has(fieldId))))
    }
  }

  function confirm(enabled) {
    if (!enabled) { setConfirmed(false); setDraft(null); return }
    const invalid = validateInputs(activeFields, inputs)
    setFieldErrors(invalid)
    if (Object.keys(invalid).length) {
      setError('Bitte prüfen Sie die markierten Angaben, bevor Sie sie bestätigen.')
      focusField(Object.keys(invalid)[0])
      return
    }
    setError('')
    setConfirmed(true)
  }

  async function generate() {
    if (busyRef.current || !confirmed || !review.length) return
    let values
    try { values = buildValues(activeFields, inputs) }
    catch (failure) {
      setFieldErrors(failure.fieldErrors ?? {})
      setConfirmed(false)
      setError(errorText(failure))
      if (failure.fieldErrors) focusField(Object.keys(failure.fieldErrors)[0])
      return
    }
    const snapshot = revision.current
    setDraft(null)
    const operation = start('entwurf')
    try {
      const result = await api.createDraft(formId, values, { signal: operation.controller.signal })
      if (!['incomplete', 'ready_for_review'].includes(result?.status) || !result?.file?.file_ref
        || ['filled', 'missing_required', 'needs_confirmation', 'conflicts', 'rejected', 'left_for_others'].some((key) => !Array.isArray(result[key]))) {
        throw new Error('Die Entwurfsantwort konnte nicht vollständig gelesen werden. Bitte erstellen Sie den Entwurf erneut.')
      }
      if (current(operation) && snapshot === revision.current) setDraft(result)
    } catch (failure) { if (current(operation)) setError(errorText(failure)) }
    finally { finish(operation) }
  }

  async function download(fileRef) {
    if (busyRef.current) throw new Error('Bitte warten Sie, bis die laufende Anfrage abgeschlossen ist.')
    const operation = start('download')
    try {
      const blob = await api.downloadPdf(fileRef, { signal: operation.controller.signal })
      if (!current(operation)) throw new DOMException('Abgebrochen', 'AbortError')
      return blob
    } finally { finish(operation) }
  }

  return <section className="formular-editor" ref={rootRef} aria-label="Formular vorbereiten" aria-busy={Boolean(busy)}>
    <div className="formular-einstieg">
      <h3>Schritt für Schritt zum PDF-Entwurf</h3>
      <p>Tragen Sie die Angaben selbst ein oder prüfen Sie einzelne Vorschläge aus Ihren Dokumenten. Bestätigen Sie anschließend die Werte für den Entwurf.</p>
    </div>
    {error && <div className="formular-fehler formular-fehler--box" role="alert" tabIndex={-1} ref={errorRef}>{error}</div>}
    {busy === 'laden' && <p className="formular-ladestatus" role="status">Formular und alle ausfüllbaren Abschnitte werden geladen …</p>}
    {forms.length > 0 && <div className="formular-auswahl">
      <label htmlFor={`${id}-form`}>Formular auswählen</label>
      <select id={`${id}-form`} value={formId} disabled={Boolean(busy)} onChange={(event) => chooseForm(event.target.value)}>
        {forms.map((form) => <option key={form.form_id} value={form.form_id}>{form.title}</option>)}
      </select>
    </div>}
    {!busy && !forms.length && !error && <p className="formular-leer">Zurzeit sind keine Formulare verfügbar.</p>}
    {!busy && !summary && error && <button type="button" className="knopf knopf--text" onClick={() => {
      if (formId) chooseForm(formId)
      else { const operation = start('laden'); api.listForms({}, { signal: operation.controller.signal }).then(async (result) => {
        if (!current(operation)) return
        if (!Array.isArray(result?.forms)) throw new Error('Die Formularliste konnte nicht gelesen werden.')
        setForms(result.forms)
        const selected = result.forms.find((form) => form.form_id === 'pva_pflegegeld')?.form_id ?? result.forms[0]?.form_id ?? ''
        setFormId(selected)
        if (selected) await fetchForm(selected, operation)
      }).catch((failure) => { if (current(operation)) setError(errorText(failure)) }).finally(() => finish(operation)) }
    }}>Formular erneut laden</button>}
    {summary && <>
      <div className="formular-kopf"><h3>{summary.title}</h3>{summary.authority && <p className="formular-hinweis">{summary.authority}</p>}
        {summary.purpose && <p>{summary.purpose}</p>}
        <p className="formular-hinweis">Pflichtangaben im PDF sind markiert. Sie können auch einen unvollständigen Entwurf erstellen.</p>
      </div>
      {hasSuggestions && <div className="formular-dokumentfreigabe">
        <label className="formular-checkbox"><input type="checkbox" checked={applicantAcknowledged} disabled={Boolean(busy)}
          onChange={(event) => { setApplicantAcknowledged(event.target.checked); invalidate() }} />
          <span>Ich prüfe nur Dokumentvorschläge, die die antragstellende Person betreffen.</span></label>
        <p className="formular-hinweis">Es wird nichts automatisch übernommen. Öffnen Sie den Vorschlag am jeweiligen Feld und prüfen Sie Seite und Originaltext.</p>
      </div>}
      {hasRepresentative && <label className="formular-checkbox formular-vertretung"><input type="checkbox" checked={representative} disabled={Boolean(busy)}
        onChange={(event) => representativeChange(event.target.checked)} /><span>Ich möchte Angaben zu einer vertretenden Person eintragen.</span></label>}
      <div className="formular-abschnitte">
        {sections.map((section, index) => {
          const representativeSection = section.subject === 'representative'
          const sectionFields = list(section.fields).filter((field) => representative || field.subject !== 'representative')
          if (representativeSection && !representative) return null
          const count = sectionFields.filter((field) => hasInput(inputs[field.field_id])).length
          const editable = section.editable && sectionFields.some(isEditable)
          return <details key={section.section_id} className={`formular-abschnitt${!editable ? ' formular-abschnitt--andere' : ''}`} open={index === 0 || undefined}>
            <summary><span>{section.title}<small>{ROLES[section.subject] || ROLES[section.filled_by] || 'Originalformular'}{section.condition ? ` · ${section.condition}` : ''}</small></span>
              <span className="formular-abschnitt__anzahl">{editable ? `${count} eingetragen` : 'Im Original'}</span></summary>
            {editable ? <div className="formular-felder">{sectionFields.map((field) => <FormularFeld key={field.field_id} field={field}
              value={inputs[field.field_id] ?? ''} onChange={(value) => change(field.field_id, value)} error={fieldErrors[field.field_id]}
              suggestions={suggestions[field.field_id] ?? []} canAdopt={applicantAcknowledged} onAdopt={(fact) => {
                if (applicantAcknowledged && field.subject === 'applicant' && !field.health_related) adopt(field.field_id, fact.value)
              }} disabled={Boolean(busy)} />)}</div>
              : <p className="formular-hinweis">Dieser Abschnitt bleibt im PDF für {ROLES[section.filled_by]?.toLowerCase() || 'die zuständige Person'} frei. Unterschriften werden von Hand ergänzt.</p>}
          </details>
        })}
      </div>
      <section className="formular-pruefung" aria-labelledby={`${id}-review`}>
        <h3 id={`${id}-review`}>Ihre eingetragenen Werte prüfen <span>{review.length}</span></h3>
        {review.length ? <ul className="formular-pruefliste">{review.map(({ field, value }) => <li key={field.field_id}>
          <div><strong>{fieldLabel(field)}</strong><span>{ROLES[field.subject]} · Seite {field.page}</span></div>
          <p>{displayFieldValue(field, value)}</p>
          <button type="button" className="knopf knopf--text" disabled={Boolean(busy)} onClick={() => focusField(field.field_id)} aria-label={`${fieldLabel(field)} bearbeiten`}>Bearbeiten</button>
        </li>)}</ul> : <p className="formular-leer">Noch keine Werte eingetragen. Leere Felder werden nicht ausgefüllt.</p>}
        <label className="formular-checkbox"><input type="checkbox" checked={confirmed} disabled={!review.length || Boolean(busy)} onChange={(event) => confirm(event.target.checked)} />
          <span>Ich habe alle oben aufgeführten Werte geprüft und bestätige sie für diesen PDF-Entwurf.</span></label>
        <p className="formular-hinweis">Jede Änderung hebt die Bestätigung auf und entfernt einen bisherigen PDF-Download.</p>
        <button type="button" className="knopf formular-erstellen" disabled={!confirmed || !review.length || Boolean(busy)} onClick={generate}>
          {busy === 'entwurf' ? 'PDF-Entwurf wird erstellt …' : 'PDF-Entwurf erstellen'}</button>
      </section>
      {draft && <div ref={resultRef} tabIndex={-1} className="formular-ergebnis-fokus"><EntwurfErgebnis key={`${draft.draft_id}-${draft.revision}`} draft={draft}
        fields={activeFields} extraMissing={representativeMissing} busy={Boolean(busy)} onDownload={download} onEdit={focusField} onAdopt={adopt} /></div>}
    </>}
  </section>
}
