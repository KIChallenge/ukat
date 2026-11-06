import test from 'node:test'
import assert from 'node:assert/strict'

const storage = new Map()
Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
  getItem: (key) => storage.get(key) ?? null,
  setItem: (key, value) => storage.set(key, String(value)),
  removeItem: (key) => storage.delete(key),
} })

const { SPRACHEN, ladeSprachwahl, speichereSprachwahl, sprachFelder } = await import('../src/sprache.js')

test('only an explicit choice is sent; automatic leaves the language to the message', () => {
  assert.deepEqual(sprachFelder(undefined), {})
  assert.deepEqual(sprachFelder({ sprache: 'auto', leicht: false }), {})
  assert.deepEqual(sprachFelder({ sprache: 'tr', leicht: true }), { sprache: 'tr', leichte_sprache: true })
  assert.deepEqual(sprachFelder({ sprache: 'auto', leicht: true }), { leichte_sprache: true })
  assert.deepEqual(sprachFelder({ sprache: 'fr', leicht: 'ja' }), {})
  // The same codes as the backend (backend/language.py), plus automatic.
  assert.deepEqual(SPRACHEN.map((s) => s.code), ['auto', 'de', 'en', 'tr', 'uk', 'bs', 'hr', 'sr', 'ar'])
})

test('the choice is remembered and broken storage falls back to automatic', () => {
  storage.clear()
  assert.deepEqual(ladeSprachwahl(), { sprache: 'auto', leicht: false })
  speichereSprachwahl({ sprache: 'uk', leicht: true })
  assert.deepEqual(ladeSprachwahl(), { sprache: 'uk', leicht: true })
  storage.set('sv.sprachwahl', '{kaputt')
  assert.deepEqual(ladeSprachwahl(), { sprache: 'auto', leicht: false })
})

test('streameFrage sends sprache and leichte_sprache with the question', async (t) => {
  const originalFetch = globalThis.fetch
  t.after(() => { globalThis.fetch = originalFetch })
  const bodies = []
  globalThis.fetch = async (url, options = {}) => {
    if (url === '/api/v1/demo/session') {
      return new Response(JSON.stringify({ csrf_token: 'token' }), { headers: { 'Content-Type': 'application/json' } })
    }
    // Only the question stream counts; selecting the chat (PUT /api/v1/demo/chat) is a separate request.
    if (url !== '/api/v1/chat/stream') {
      return new Response(JSON.stringify({}), { headers: { 'Content-Type': 'application/json' } })
    }
    bodies.push(JSON.parse(options.body))
    return new Response('event: done\ndata: {"ok":true}\n\n', { headers: { 'Content-Type': 'text/event-stream' } })
  }
  storage.clear()
  storage.set('sv.sitzung.besitzer', 'owner-a')
  const session = await import('../src/api/sitzung.js?sprache-test')
  await session.sitzungFuer('owner-a')
  for (const sprachwahl of [{ sprache: 'en', leicht: true }, { sprache: 'auto', leicht: false }]) {
    for await (const ereignis of await session.streameFrage('How do I apply?', { sprachwahl, dokumente: [] })) {
      assert.equal(ereignis.event, 'done')
    }
  }
  assert.deepEqual(bodies, [{ frage: 'How do I apply?', sprache: 'en', leichte_sprache: true }, { frage: 'How do I apply?' }])
})
