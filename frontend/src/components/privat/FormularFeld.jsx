import { useId } from 'react'
import { isEditable, isYearField, normalizeFieldValue } from '../../forms/model.js'

const SEX = { female: 'weiblich', male: 'männlich', diverse: 'divers', not_stated: 'keine Angabe' }
const MARITAL = { ledig: 'ledig', verheiratet: 'verheiratet', verwitwet: 'verwitwet', geschieden: 'geschieden',
  eingetragene_partnerschaft: 'eingetragene Partnerschaft', ehemalige_eingetragene_partnerschaft: 'ehemalige eingetragene Partnerschaft',
  lebensgemeinschaft: 'Lebensgemeinschaft' }
const LABELS = { 'Fam.Name': 'Familienname', VSNR_1: 'Versicherungsnummer', 'Antrag Pflg': 'Art des Antrags' }

export const fieldLabel = (field) => LABELS[field.label] ?? field.label ?? field.field_id
export const hasInput = (value) => value !== undefined && value !== null && !(typeof value === 'string' && !value.trim())

export function displayFieldValue(field, value) {
  if (isYearField(field)) {
    try { return normalizeFieldValue(field, value) } catch { return String(value ?? '') }
  }
  if (value === true) return 'Ja'
  if (value === false) return 'Nein'
  const option = field?.options?.find((item) => item.value === value)
  if (option) return option.label
  const dictionary = field?.canonical_key === 'person.sex' ? SEX : field?.canonical_key === 'person.marital_status' ? MARITAL : null
  if (dictionary?.[value]) return dictionary[value]
  if (/^\d{4}-\d{2}-\d{2}$/.test(String(value))) return String(value).split('-').reverse().join('.')
  return String(value ?? '')
}

export function asInputValue(field, value) {
  if (isYearField(field)) {
    try { return normalizeFieldValue(field, value) } catch { return value }
  }
  if (field.type === 'date' || ['person.birth_date', 'person.marital_status_since'].includes(field.canonical_key)) {
    const german = /^(\d{1,2})\.(\d{1,2})\.(\d{4})$/.exec(String(value))
    return german ? `${german[3]}-${german[2].padStart(2, '0')}-${german[1].padStart(2, '0')}` : value
  }
  if (field.type !== 'choice') {
    const dictionary = field.canonical_key === 'person.sex' ? SEX : field.canonical_key === 'person.marital_status' ? MARITAL : null
    if (dictionary) return Object.keys(dictionary).find((key) => key === value || dictionary[key] === value) ?? value
  }
  return value
}

export default function FormularFeld({ field, value = '', onChange, error, suggestions = [], canAdopt = false, onAdopt, disabled = false }) {
  const id = useId()
  const label = fieldLabel(field)
  const editable = isEditable(field)
  const year = isYearField(field)
  const date = !year && (field.type === 'date' || ['person.birth_date', 'person.marital_status_since'].includes(field.canonical_key))
  const dictionary = field.type !== 'choice' && (field.canonical_key === 'person.sex' ? SEX : field.canonical_key === 'person.marital_status' ? MARITAL : null)
  const options = field.type === 'choice' ? field.options ?? [] : dictionary ? Object.entries(dictionary).map(([option, text]) => ({ value: option, label: text })) : null
  const evidence = suggestions.filter((fact) => fact.evidence?.quote && Number.isInteger(fact.evidence?.page))
  const describedBy = [year || field.format_hint || field.health_related || !editable ? `${id}-hint` : '', error ? `${id}-error` : ''].filter(Boolean).join(' ') || undefined
  const shared = { id, disabled: disabled || !editable, 'aria-invalid': Boolean(error), 'aria-describedby': describedBy }

  return (
    <div className={`formular-feld${field.type === 'multiline' ? ' formular-feld--breit' : ''}`} data-field-id={field.field_id}>
      {editable ? <label htmlFor={id}>{label}{field.required && <span className="formular-feld__pflicht"> Pflichtangabe im PDF</span>}</label>
        : <strong>{label}</strong>}
      {label !== field.label && field.label && <span className="formular-feld__original">Im Formular: {field.label}</span>}
      {!editable ? <p id={`${id}-hint`} className="formular-hinweis">{field.fill_policy === 'signature_only' || field.type === 'signature' ? 'Im ausgedruckten Formular unterschreiben.' : 'Wird von der zuständigen Stelle ausgefüllt.'}</p>
        : field.type === 'checkbox' ? <select {...shared} value={value === true ? 'true' : value === false ? 'false' : ''}
          onChange={(event) => onChange(event.target.value === '' ? '' : event.target.value === 'true')}>
          <option value="">Bitte auswählen</option><option value="true">Ja</option><option value="false">Nein</option>
        </select>
          : options ? <select {...shared} value={asInputValue(field, value)} onChange={(event) => onChange(event.target.value)}>
            <option value="">Bitte auswählen</option>{options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
          </select>
            : field.type === 'multiline' ? <textarea {...shared} rows={3} value={value} maxLength={field.max_length} onChange={(event) => onChange(event.target.value)} />
              : <input {...shared} type={date ? 'date' : field.canonical_key === 'person.email' ? 'email' : 'text'}
                inputMode={year || field.canonical_key === 'person.svnr' || field.canonical_key === 'address.postal_code' ? 'numeric' : field.canonical_key === 'person.phone' ? 'tel' : undefined}
                placeholder={year ? 'JJJJ' : undefined} autoComplete="off" value={asInputValue(field, value)} maxLength={year ? 4 : date ? undefined : field.max_length} onChange={(event) => onChange(event.target.value)} />}
      {editable && (year || field.format_hint || field.health_related) && <p id={`${id}-hint`} className="formular-hinweis">
        {field.health_related ? 'Nur Ihre eigene ausdrückliche Angabe. Keine Übernahme aus Dokumenten.' : year ? 'Vierstelliges Geburtsjahr (JJJJ).' : date ? 'Tag, Monat und Jahr auswählen.' : field.format_hint}
      </p>}
      {error && <p id={`${id}-error`} className="formular-fehler">{error}</p>}
      {editable && evidence.length > 0 && <details className="formular-vorschlaege">
        <summary>{evidence.length === 1 ? 'Vorschlag aus einem Dokument prüfen' : `${evidence.length} Vorschläge aus Dokumenten vergleichen`}</summary>
        {evidence.length > 1 && <p className="formular-hinweis">Vergleichen Sie die Angaben und wählen Sie selbst einen passenden Wert.</p>}
        {evidence.map((fact, index) => <div className="formular-vorschlag" key={`${fact.document_id ?? fact.evidence.document_id}-${index}`}>
          <strong>{displayFieldValue(field, fact.value)}</strong>
          <span className="formular-hinweis">{fact.filename || 'Hochgeladenes Dokument'} · Seite {fact.evidence.page}</span>
          <blockquote>{fact.evidence.quote}</blockquote>
          <button type="button" className="knopf knopf--text" disabled={disabled || !canAdopt} onClick={() => onAdopt?.(fact)}
            aria-label={`${label}: ${displayFieldValue(field, fact.value)} übernehmen`}>Diesen Wert übernehmen</button>
        </div>)}
        {!canAdopt && <p className="formular-hinweis">Bestätigen Sie zuerst oben, dass die Vorschläge die antragstellende Person betreffen.</p>}
      </details>}
    </div>
  )
}
