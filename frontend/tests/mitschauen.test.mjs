import test from 'node:test'
import assert from 'node:assert/strict'
import { entschluessle, ladeSchluessel, neuerSchluessel, verschluessle } from '../src/begleiter/geheim.js'

test('a frame encrypted with the host key decrypts with the key text from the link', async () => {
  const { schluessel, text } = await neuerSchluessel()
  assert.match(text, /^[A-Za-z0-9_-]{43}$/)
  const zuschauer = await ladeSchluessel(text)
  const bytes = await verschluessle(schluessel, { k: 'm', v: 'abc', d: { type: 'zeiger', x: 0.5, y: 0.25 } })
  assert.deepEqual(await entschluessle(zuschauer, bytes, 4096), { k: 'm', v: 'abc', d: { type: 'zeiger', x: 0.5, y: 0.25 } })
})

test('a wrong key, a tampered byte or an oversized frame gives null', async () => {
  const { schluessel } = await neuerSchluessel()
  const fremd = await ladeSchluessel((await neuerSchluessel()).text)
  const bytes = await verschluessle(schluessel, { k: 'ping', v: 'abc' })
  assert.equal(await entschluessle(fremd, bytes, 4096), null)
  const verfaelscht = bytes.slice()
  verfaelscht[verfaelscht.length - 1] ^= 1
  assert.equal(await entschluessle(schluessel, verfaelscht, 4096), null)
  const gross = await verschluessle(schluessel, { d: 'x'.repeat(5000) })
  assert.equal(await entschluessle(schluessel, gross, 4096), null)
})

test('malformed key text is refused', async () => {
  assert.equal(await ladeSchluessel(''), null)
  assert.equal(await ladeSchluessel('kurz'), null)
  assert.equal(await ladeSchluessel(null), null)
})

test('Diagnose: lesbarer Rat für jeden Fehlerfall, nie leer', async () => {
  const { diagnoseRat } = await import('../src/begleiter/kanal.js')
  assert.match(diagnoseRat({ server: false }), /Startskript/)
  assert.match(diagnoseRat({ server: true, weiterleitung: false }), /WebSocket/)
  assert.match(diagnoseRat({ server: true, weiterleitung: true, sichereAdresse: false, verschluesselung: false }), /https/)
  assert.match(diagnoseRat({ server: true, weiterleitung: true, sichereAdresse: true, verschluesselung: true }), /Client-Isolation/)
  assert.equal(diagnoseRat(null), null)
})
