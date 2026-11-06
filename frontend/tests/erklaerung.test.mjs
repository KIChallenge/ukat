import test from 'node:test'
import assert from 'node:assert/strict'
import { normalisiereFrage } from '../src/api/normalisieren.js'

const antwort = (erklaerung) => ({ status: 'belegt', antwort: 'Zitat', quellen: [], aussagen: [], erklaerung })

test('the explanation keeps the backend hint for the visible „KI-Erklärung“ label', () => {
  const daten = normalisiereFrage(antwort({ text: 'Die ÖGK ist zuständig.', sprache: 'de', leichte_sprache: false,
    hinweis: 'KI-Erklärung / AI explanation: freie Paraphrase, kein Originalzitat.' }))
  assert.equal(daten.erklaerung.text, 'Die ÖGK ist zuständig.')
  assert.equal(daten.erklaerung.hinweis, 'KI-Erklärung / AI explanation: freie Paraphrase, kein Originalzitat.')
  assert.equal(daten.antwort, 'Zitat')
})

test('a missing or malformed hint becomes empty (the label falls back to its own text); no text, no explanation', () => {
  assert.equal(normalisiereFrage(antwort({ text: 'Erklärung', hinweis: 3 })).erklaerung.hinweis, '')
  assert.equal(normalisiereFrage(antwort({ text: '  ', hinweis: 'x' })).erklaerung, null)
})
