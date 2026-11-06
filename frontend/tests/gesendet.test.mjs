import test from 'node:test'
import assert from 'node:assert/strict'
import { ladeGesendete, normalisiereGesendet } from '../src/api/dokumente.js'

test('normalisiereGesendet liest Felder und baut den PDF-Pfad', () => {
  const d = normalisiereGesendet({ id: 'g1', titel: 'Antrag', institution: 'ÖGK', status: 'sent', pdf_url: '/api/v1/drafts/x/pdf' })
  assert.equal(d.titel, 'Antrag')
  assert.equal(d.status, 'Gesendet')
  assert.equal(d.pdfUrl, '/api/v1/drafts/x/pdf')
  assert.equal(normalisiereGesendet({ titel: 'ohne id' }), null)
})

test('ladeGesendete sortiert neueste zuerst und wirft bei 404', async (t) => {
  const original = globalThis.fetch
  t.after(() => { globalThis.fetch = original })
  globalThis.fetch = async () => new Response(JSON.stringify({ documents: [
    { id: 'a', titel: 'Alt', gesendet_am: '2026-11-01T08:00:00Z' },
    { id: 'b', titel: 'Neu', gesendet_am: '2026-11-05T08:00:00Z' },
  ] }), { status: 200, headers: { 'Content-Type': 'application/json' } })
  assert.deepEqual((await ladeGesendete('konto')).map((d) => d.id), ['b', 'a'])
  globalThis.fetch = async () => new Response('{}', { status: 404 })
  await assert.rejects(ladeGesendete('konto'))
})
