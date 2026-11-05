import test from 'node:test'
import assert from 'node:assert/strict'
import { isEditable, buildValues, identitySuggestions, normalizeFieldValue, validateInputs } from '../src/forms/model.js'
import * as formModel from '../src/forms/model.js'

const field = (overrides = {}) => ({ field_id: 'name', type: 'text', fill_policy: 'auto',
  subject: 'applicant', health_related: false, canonical_key: 'person.family_name', ...overrides })
const fact = (overrides = {}) => ({ fact_id: 'fact_1', type: 'identity', sensitivity: 'identity',
  key: 'person.family_name', value: 'Synthetic', evidence: { document_id: 'doc', page: 1, quote: 'Synthetic' }, ...overrides })

test('editable fields require applicant/representative policy and never include signature/institution fields', () => {
  assert.equal(isEditable(field()), true)
  assert.equal(isEditable(field({ subject: 'representative', fill_policy: 'confirm' })), true)
  assert.equal(isEditable(field({ health_related: true, fill_policy: 'confirm' })), true)
  for (const overrides of [{ type: 'signature' }, { fill_policy: 'signature_only' },
    { fill_policy: 'institution_only' }, { subject: 'physician' }, { subject: 'institution' },
    { section_filled_by: 'physician' }, { section_subject: 'institution' }, { fill_policy: 'unknown' }]) {
    assert.equal(isEditable(field(overrides)), false)
  }
})

test('values include only explicit nonempty editable field IDs, with false and zero preserved', () => {
  const fields = [field(), field({ field_id: 'empty' }), field({ field_id: 'check', type: 'checkbox' }),
    field({ field_id: 'zero' }), field({ field_id: 'sign', type: 'signature' }),
    field({ field_id: 'doctor', fill_policy: 'institution_only' })]
  const values = buildValues(fields, { name: '  Synthetic  ', empty: '  ', check: false, zero: 0,
    sign: 'No signature', doctor: 'No institution value', unknown: 'No extra field' })
  assert.deepEqual(values, [
    { field_id: 'name', value: 'Synthetic', origin: 'user_stated' },
    { field_id: 'check', value: false, origin: 'user_stated' },
    { field_id: 'zero', value: 0, origin: 'user_stated' },
  ])
  assert.deepEqual(buildValues(fields, {}), [])
})

test('health values are accepted only as explicit per-field inputs, never as document suggestions', () => {
  const health = field({ field_id: 'health', canonical_key: 'care.uses_wheelchair', health_related: true,
    type: 'multiline', fill_policy: 'confirm' })
  assert.deepEqual(buildValues([health], { health: 'Ausdrücklich selbst eingetragen.' }), [
    { field_id: 'health', value: 'Ausdrücklich selbst eingetragen.', origin: 'user_stated' },
  ])
  assert.deepEqual(identitySuggestions([health], [fact({ key: 'care.uses_wheelchair', value: 'yes' })]), {})
})

test('identity suggestions preserve every conflicting value/evidence and do not fill inputs', () => {
  const fields = [field(), field({ field_id: 'representative', subject: 'representative' }),
    field({ field_id: 'health', health_related: true }), field({ field_id: 'doctor', fill_policy: 'institution_only' })]
  const facts = [fact(), fact({ fact_id: 'fact_2', value: 'Different' })]
  const before = JSON.stringify({ fields, facts })
  const suggestions = identitySuggestions(fields, facts)
  assert.deepEqual(suggestions, { name: facts })
  assert.equal(JSON.stringify({ fields, facts }), before)
  assert.deepEqual(buildValues(fields, {}), [])
})

test('health, unrelated and other-person facts cannot become identity suggestions', () => {
  const facts = [fact({ sensitivity: 'health' }), fact({ type: 'recommendation' }),
    fact({ key: 'address.city' }), fact({ subject: 'representative' }), fact({ person_id: 'other_person' }),
    fact({ value: '' }), fact({ value: {} })]
  assert.deepEqual(identitySuggestions([field()], facts), {})
  assert.deepEqual(identitySuggestions([field({ canonical_key: 'care.pflegegeld_level' })],
    [fact({ key: 'care.pflegegeld_level', value: '3' })]), {})
})

test('suggestions match safe field types, choice options, checkbox booleans and ISO dates', () => {
  const fields = [field({ field_id: 'choice', type: 'choice', options: [{ value: 'at', label: 'Österreich' }],
    canonical_key: 'person.citizenship' }), field({ field_id: 'date', type: 'date', canonical_key: 'person.birth_date' }),
    field({ field_id: 'checkbox', type: 'checkbox' }), field({ field_id: 'multiline', type: 'multiline' })]
  const at = fact({ key: 'person.citizenship', value: 'at' })
  const date = fact({ key: 'person.birth_date', value: '2000-01-02' })
  const bool = fact({ value: false })
  const suggestions = identitySuggestions(fields, [at, date, bool,
    fact({ key: 'person.citizenship', value: 'not_an_option' }), fact({ key: 'person.birth_date', value: '2000-02-31' })])
  assert.deepEqual(suggestions, { choice: [at], date: [date], checkbox: [bool] })
})

test('text-based birth dates render in German PDF format while date controls remain ISO', () => {
  const birth = field({ canonical_key: 'person.birth_date' })
  assert.equal(normalizeFieldValue(birth, '2000-01-02'), '02.01.2000')
  assert.equal(normalizeFieldValue(birth, '2.1.2000'), '02.01.2000')
  assert.equal(normalizeFieldValue({ ...birth, type: 'date' }, '02.01.2000'), '2000-01-02')
  for (const value of ['2000-02-31', '01.01.1899', '2999-01-01', '01.01.00']) {
    assert.throws(() => normalizeFieldValue(birth, value), /Datum/)
  }
})

test('Reha birth-year field serializes only the year from an explicit year or valid full birth date', () => {
  // sv_reha_kur_antrag.yaml: Geburtsjahr {key: person.birth_date, format: year}.
  // The API exposes text/label/key (and optionally max_length), not the YAML format.
  const year = field({ field_id: 'Geburtsjahr', label: 'Geburtsjahr', canonical_key: 'person.birth_date', max_length: 4 })
  for (const value of ['2000', 2000, '2000-01-02', '2.1.2000']) {
    assert.equal(normalizeFieldValue(year, value), '2000')
  }
  assert.deepEqual(buildValues([year], { Geburtsjahr: '2000-01-02' }), [
    { field_id: 'Geburtsjahr', value: '2000', origin: 'user_stated' },
  ])
  const birth = fact({ key: 'person.birth_date', value: '2000-01-02' })
  assert.deepEqual(identitySuggestions([year], [birth]), { Geburtsjahr: [birth] })
  assert.equal(normalizeFieldValue(year, String(new Date().getFullYear())), String(new Date().getFullYear()))
  for (const value of ['1899', String(new Date().getFullYear() + 1), '00', '2000-02-31', '2999-01-01', '01.01.1899']) {
    assert.throws(() => normalizeFieldValue(year, value), /Jahr|Datum/)
  }
  const future = new Date()
  future.setDate(future.getDate() + 2)
  const futureDate = `${future.getFullYear()}-${String(future.getMonth() + 1).padStart(2, '0')}-${String(future.getDate()).padStart(2, '0')}`
  assert.throws(() => normalizeFieldValue(year, futureDate), /Datum/)
})

test('year detection requires the birth-date key and explicit birth-year metadata', () => {
  assert.equal(typeof formModel.isYearField, 'function')
  const birth = field({ canonical_key: 'person.birth_date' })
  assert.equal(formModel.isYearField({ ...birth, field_id: 'Geburtsjahr' }), true)
  assert.equal(formModel.isYearField({ ...birth, label: 'Geburtsjahr der versicherten Person' }), true)
  assert.equal(formModel.isYearField({ ...birth, max_length: 4 }), true)
  assert.equal(formModel.isYearField({ ...birth, field_id: 'Geburtsdatum', label: 'Geburtsdatum', max_length: 10 }), false)
  assert.equal(formModel.isYearField({ ...birth, canonical_key: 'address.postal_code', max_length: 4 }), false)
  assert.equal(formModel.isYearField({ ...birth, canonical_key: 'person.marital_status_since', label: 'Geburtsjahr' }), false)
  assert.equal(formModel.isYearField(null), false)
})

test('canonical validation checks SVNR checksum, IBAN checksum and identity formatting', () => {
  const normalize = (key, value) => normalizeFieldValue(field({ canonical_key: key }), value)
  assert.equal(normalize('person.svnr', '1000 010190'), '1000010190')
  assert.throws(() => normalize('person.svnr', '1001010190'), /Sozialversicherungsnummer/)
  assert.equal(normalize('bank.iban', 'at61 1904 3002 3457 3201'), 'AT611904300234573201')
  assert.throws(() => normalize('bank.iban', 'AT621904300234573201'), /IBAN/)
  assert.equal(normalize('person.sex', 'female'), 'weiblich')
  assert.equal(normalize('person.sex', 'weiblich'), 'weiblich')
  assert.equal(normalize('person.marital_status', 'eingetragene_partnerschaft'), 'eingetragene Partnerschaft')
  assert.equal(normalize('person.citizenship', 'AT'), 'Österreich')
  for (const [key, value] of [['person.email', 'bad'], ['person.phone', 'abc'],
    ['address.postal_code', '1'], ['care.pflegegeld_level', '8']]) {
    assert.throws(() => normalize(key, value))
  }
  assert.equal(normalize('care.pflegegeld_level', '3'), 3)
  const choice = field({ canonical_key: 'care.pflegegeld_level', type: 'choice', options: [{ value: '3', label: 'Stufe 3' }] })
  assert.equal(normalizeFieldValue(choice, '3'), '3')
  assert.throws(() => normalize('person.phone', '------'))
})

test('invalid explicit nonempty inputs stop serialization with field-specific errors', () => {
  const fields = [field({ field_id: 'birth', canonical_key: 'person.birth_date' }),
    field({ field_id: 'svnr', canonical_key: 'person.svnr' }),
    field({ field_id: 'short', max_length: 3 }), field({ field_id: 'optional' })]
  const inputs = { birth: '2000-02-31', svnr: 'bad', short: 'too long' }
  const errors = validateInputs(fields, inputs)
  assert.deepEqual(Object.keys(errors), ['birth', 'svnr', 'short'])
  assert.throws(() => buildValues(fields, inputs), (error) => {
    assert.deepEqual(error.fieldErrors, errors)
    return true
  })
  assert.deepEqual(validateInputs(fields, {}), {})
  const values = buildValues(fields, { birth: '2000-01-02' })
  assert.deepEqual(values, [{ field_id: 'birth', value: '02.01.2000', origin: 'user_stated' }])
})
