const INPUT_TYPES = new Set(['text', 'multiline', 'date', 'checkbox', 'choice'])
const SUBJECTS = new Set(['applicant', 'representative'])
const IDENTITY_KEYS = new Set([
  'person.family_name', 'person.given_name', 'person.title', 'person.former_names', 'person.birth_date',
  'person.sex', 'person.svnr', 'person.citizenship', 'person.birth_country', 'person.marital_status',
  'person.marital_status_since', 'person.phone', 'person.email', 'address.street', 'address.house_number',
  'address.stair', 'address.door', 'address.postal_code', 'address.city', 'address.country',
])
const SEX = { female: 'weiblich', male: 'männlich', diverse: 'divers', not_stated: 'keine Angabe' }
const MARITAL = { ledig: 'ledig', verheiratet: 'verheiratet', verwitwet: 'verwitwet', geschieden: 'geschieden',
  eingetragene_partnerschaft: 'eingetragene Partnerschaft',
  ehemalige_eingetragene_partnerschaft: 'ehemalige eingetragene Partnerschaft', lebensgemeinschaft: 'Lebensgemeinschaft' }
const empty = (value) => value === undefined || value === null || (typeof value === 'string' && !value.trim())

/** The fields API omits YAML's format:year; recognize only explicit birth-year metadata. */
export function isYearField(field) {
  return Boolean(field?.canonical_key === 'person.birth_date'
    && (/geburtsjahr/i.test(`${field.field_id ?? ''} ${field.label ?? ''}`) || field.max_length === 4))
}

export function isEditable(field) {
  return Boolean(field && typeof field.field_id === 'string' && field.field_id
    && INPUT_TYPES.has(field.type) && ['auto', 'confirm'].includes(field.fill_policy)
    && SUBJECTS.has(field.subject)
    && (field.section_filled_by === undefined || field.section_filled_by === 'applicant')
    && (field.section_subject === undefined || SUBJECTS.has(field.section_subject)))
}

function parsedDate(value, pastOnly) {
  const iso = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(value))
  const german = /^(\d{1,2})\.(\d{1,2})\.(\d{4})$/.exec(String(value))
  const [year, month, day] = iso ? iso.slice(1).map(Number)
    : german ? [Number(german[3]), Number(german[2]), Number(german[1])] : []
  const date = new Date(Date.UTC(year, month - 1, day))
  const today = new Date()
  const latest = Date.UTC(today.getFullYear() + (pastOnly ? 0 : 1), today.getMonth(), today.getDate())
  if (!year || year < 1900 || date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1
    || date.getUTCDate() !== day || date.getTime() > latest) {
    throw new Error(pastOnly ? 'Bitte geben Sie ein gültiges Datum ab 1900 bis heute ein.'
      : 'Bitte geben Sie ein gültiges Datum ab 1900 und höchstens ein Jahr in der Zukunft ein.')
  }
  const mm = String(month).padStart(2, '0'), dd = String(day).padStart(2, '0')
  return { iso: `${year}-${mm}-${dd}`, german: `${dd}.${mm}.${year}` }
}

function displayEnum(values, value, label) {
  const canonical = Object.hasOwn(values, value) ? value
    : Object.keys(values).find((key) => values[key] === value)
  if (!canonical) throw new Error(`Bitte wählen Sie einen gültigen Wert für ${label}.`)
  return values[canonical]
}

/** Validate explicit values and render text-based PDF fields without filling other fields. */
export function normalizeFieldValue(field, input) {
  if (empty(input)) return ''
  if (!isEditable(field)) throw new Error('Dieses Feld wird von einer anderen Person ausgefüllt oder unterschrieben.')
  let value = typeof input === 'string' ? input.trim() : input
  if (field.type === 'checkbox') {
    if (typeof value !== 'boolean') throw new Error('Bitte wählen Sie ausdrücklich Ja oder Nein.')
    return value
  }
  if (!(typeof value === 'string' || Number.isSafeInteger(value))) throw new Error('Bitte geben Sie einen gültigen Feldwert ein.')
  const key = field.canonical_key
  if (isYearField(field)) {
    const text = String(value)
    if (/^\d{4}$/.test(text)) {
      if (Number(text) < 1900 || Number(text) > new Date().getFullYear()) {
        throw new Error('Bitte geben Sie ein gültiges vierstelliges Geburtsjahr ab 1900 bis zum aktuellen Jahr ein.')
      }
      value = text
    } else {
      value = parsedDate(value, true).iso.slice(0, 4)
    }
  } else if (field.type === 'date' || ['person.birth_date', 'person.marital_status_since'].includes(key)) {
    const date = parsedDate(value, ['person.birth_date', 'person.marital_status_since'].includes(key))
    value = field.type === 'date' ? date.iso : date.german
  } else if (key === 'person.svnr') {
    value = String(value).replace(/\s/g, '')
    const weights = [3, 7, 9, 0, 5, 8, 4, 2, 1, 6]
    if (!/^[1-9]\d{9}$/.test(value) || weights.reduce((sum, weight, index) => sum + Number(value[index]) * weight, 0) % 11 !== Number(value[3])) {
      throw new Error('Bitte geben Sie eine gültige zehnstellige Sozialversicherungsnummer mit korrekter Prüfziffer ein.')
    }
  } else if (key === 'bank.iban') {
    value = String(value).replace(/\s/g, '').toUpperCase()
    if (!/^[A-Z]{2}\d{2}[A-Z0-9]{10,30}$/.test(value) || value.startsWith('AT') && value.length !== 20) {
      throw new Error('Bitte geben Sie eine gültige IBAN ein.')
    }
    const digits = (value.slice(4) + value.slice(0, 4)).replace(/[A-Z]/g, (char) => String(char.charCodeAt(0) - 55))
    let remainder = 0
    for (const digit of digits) remainder = (remainder * 10 + Number(digit)) % 97
    if (remainder !== 1) throw new Error('Bitte prüfen Sie die Prüfziffer der IBAN.')
  } else if (key === 'person.sex') {
    const display = displayEnum(SEX, value, 'Geschlecht')
    if (field.type !== 'choice') value = display
  } else if (key === 'person.marital_status') {
    const display = displayEnum(MARITAL, value, 'Familienstand')
    if (field.type !== 'choice') value = display
  } else if (key === 'person.citizenship' && field.type !== 'choice' && ['AT', 'AUT', 'ÖSTERREICH'].includes(String(value).toUpperCase())) {
    value = 'Österreich'
  } else if (key === 'person.email' && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(String(value))) {
    throw new Error('Bitte geben Sie eine gültige E-Mail-Adresse ein.')
  } else if (key === 'person.phone' && (!/^\+?[\d /()-]{6,20}$/.test(String(value)) || !/\d/.test(String(value)))) {
    throw new Error('Bitte geben Sie eine gültige Telefonnummer ein.')
  } else if (key === 'address.postal_code' && !/^\d{4,5}$/.test(String(value))) {
    throw new Error('Bitte geben Sie eine gültige vier- oder fünfstellige Postleitzahl ein.')
  } else if (key === 'care.pflegegeld_level') {
    if (!/^[1-7]$/.test(String(value))) throw new Error('Bitte geben Sie eine Pflegegeldstufe von 1 bis 7 ein.')
    if (field.type !== 'choice') value = Number(value)
  }
  if (field.type === 'choice' && !(field.options ?? []).some((option) => option.value === value)) {
    throw new Error('Bitte wählen Sie eine der angebotenen Antworten.')
  }
  if (field.max_length && String(value).length > field.max_length) {
    throw new Error(`Bitte verwenden Sie höchstens ${field.max_length} Zeichen.`)
  }
  return value
}

export function validateInputs(fields, inputs) {
  const errors = []
  for (const field of fields) {
    if (!isEditable(field) || !Object.hasOwn(inputs, field.field_id) || empty(inputs[field.field_id])) continue
    try { normalizeFieldValue(field, inputs[field.field_id]) }
    catch (error) { errors.push([field.field_id, error.message]) }
  }
  return Object.fromEntries(errors)
}

/** inputs contains only manually typed or individually adopted-and-reviewed scalar values. */
export function buildValues(fields, inputs) {
  const fieldErrors = validateInputs(fields, inputs)
  if (Object.keys(fieldErrors).length) throw Object.assign(new Error('Bitte prüfen Sie die markierten Formularfelder.'), { fieldErrors })
  return fields.filter((field) => isEditable(field) && Object.hasOwn(inputs, field.field_id) && !empty(inputs[field.field_id]))
    .map((field) => ({ field_id: field.field_id, value: normalizeFieldValue(field, inputs[field.field_id]), origin: 'user_stated' }))
}

/** Facts remain suggestions with all competing values/evidence; adoption belongs to the UI. */
export function identitySuggestions(fields, facts) {
  const suggestions = []
  for (const field of fields) {
    if (!isEditable(field) || field.subject !== 'applicant' || field.health_related !== false
      || !IDENTITY_KEYS.has(field.canonical_key) || field.type === 'multiline') continue
    const candidates = facts.filter((fact) => {
      if (fact.type !== 'identity' || fact.sensitivity !== 'identity' || fact.key !== field.canonical_key
        || empty(fact.value) || fact.subject !== undefined && fact.subject !== 'applicant'
        || fact.person_id !== undefined && !['self', 'applicant'].includes(fact.person_id)) return false
      try { normalizeFieldValue(field, fact.value); return true } catch { return false }
    })
    if (candidates.length) suggestions.push([field.field_id, candidates])
  }
  return Object.fromEntries(suggestions)
}
