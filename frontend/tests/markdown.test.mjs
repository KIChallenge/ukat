import test from 'node:test'
import assert from 'node:assert/strict'
import { quellenNummer, verweisIds, vorbereiten } from '../src/markdown.js'

const link = (id) => `[${id}](#quelle-${id})`

test('single source references become links', () => {
  assert.equal(vorbereiten('Pflegegeld gibt es ab Stufe 1 [Q1].'), `Pflegegeld gibt es ab Stufe 1 ${link('Q1')}.`)
})

test('combined references with commas and semicolons become one chip per source', () => {
  assert.equal(vorbereiten('Das gilt weiter [Q1, Q7].'), `Das gilt weiter ${link('Q1')} ${link('Q7')}.`)
  assert.equal(vorbereiten('Siehe [Q2;Q3]'), `Siehe ${link('Q2')} ${link('Q3')}`)
  assert.equal(vorbereiten('Siehe [Q2, 5]'), `Siehe ${link('Q2')} ${link('Q5')}`)
  assert.equal(vorbereiten('Siehe [Q1 und Q4]'), `Siehe ${link('Q1')} ${link('Q4')}`)
})

test('ranges are expanded and duplicates removed', () => {
  assert.deepEqual(verweisIds('Q2–Q4'), ['Q2', 'Q3', 'Q4'])
  assert.deepEqual(verweisIds('Q2-4'), ['Q2', 'Q3', 'Q4'])
  assert.deepEqual(verweisIds('Q1, Q3 bis Q5, Q3'), ['Q1', 'Q3', 'Q4', 'Q5'])
  assert.equal(vorbereiten('[Q1–Q3]'), [link('Q1'), link('Q2'), link('Q3')].join(' '))
})

test('implausible or foreign brackets stay plain text', () => {
  assert.equal(verweisIds('Q5–Q2'), null)
  assert.equal(verweisIds('Q1–Q99'), null)
  assert.equal(vorbereiten('[Q5–Q2]'), '[Q5–Q2]')
  assert.equal(vorbereiten('[Quelle 1]'), '[Quelle 1]')
  assert.equal(vorbereiten('[Q1](https://example.test)'), '[Q1](https://example.test)')
})

test('references inside verbatim quotes are escaped, not linked', () => {
  assert.equal(vorbereiten('„Text [Q1, Q2] hier“'), '„Text \\[Q1, Q2\\] hier“')
})

test('displayed source numbers are consecutive in list order, text references use the same mapping', () => {
  const ids = ['Q1', 'Q3']
  assert.equal(quellenNummer('Q1', ids), '1')
  assert.equal(quellenNummer('Q3', ids), '2')
  const luecken = ['Q4', 'Q7', 'Q8']
  assert.deepEqual(luecken.map((id) => quellenNummer(id, luecken)), ['1', '2', '3'])
  assert.equal(quellenNummer('Q2', luecken), null)
})
