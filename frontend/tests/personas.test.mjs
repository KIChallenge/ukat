import test from 'node:test'
import assert from 'node:assert/strict'
import { GAST, PERSONAS, STANDARD_FRAGEN, personaZeile, willkommenFragen } from '../src/personas.js'

const maria = PERSONAS.find((person) => person.id === 'maria')

test('persona questions come first, standard questions only fill up', () => {
  const fragen = willkommenFragen(maria)
  assert.equal(fragen.length, 4)
  assert.deepEqual(fragen.slice(0, maria.fragen.length), maria.fragen)
  assert.deepEqual(fragen.slice(maria.fragen.length), STANDARD_FRAGEN.slice(0, 4 - maria.fragen.length))
})

test('every persona shows all of its own questions', () => {
  for (const persona of [...PERSONAS, GAST]) {
    const fragen = willkommenFragen(persona)
    for (const frage of persona.fragen) assert.ok(fragen.includes(frage), `${persona.id}: ${frage}`)
  }
})

test('without a persona the standard questions are shown, duplicates removed', () => {
  assert.deepEqual(willkommenFragen(undefined), STANDARD_FRAGEN.slice(0, 4))
  assert.deepEqual(willkommenFragen({ fragen: ['Was ist Pflegegeld?'] }), [
    'Was ist Pflegegeld?', ...STANDARD_FRAGEN.filter((frage) => frage !== 'Was ist Pflegegeld?').slice(0, 3),
  ])
})

test('persona line uses only existing fields and is empty without a situation', () => {
  assert.equal(personaZeile(maria), `Maria Beispiel, ${maria.kurz} – ${maria.situation}`)
  assert.equal(personaZeile(GAST), '')
  assert.equal(personaZeile(undefined), '')
})
