import test from 'node:test'
import assert from 'node:assert/strict'

const sessionPath = '/api/v1/demo/session'
const privatePath = '/api/v1/tools/list_documents'
const chatPath = '/api/v1/demo/chat'
const ownerKey = 'sv.sitzung.besitzer'
let importId = 0

const json = (value, status = 200) => new Response(JSON.stringify(value), {
  status, headers: { 'Content-Type': 'application/json' },
})

async function sessionHarness(t, handle, { handlesChats = false } = {}) {
  const storageDescriptor = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  const originalFetch = globalThis.fetch
  const storage = new Map([[ownerKey, 'owner-a|chat-1']])
  const calls = []
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: (key) => storage.get(key) ?? null,
    setItem: (key, value) => storage.set(key, String(value)),
    removeItem: (key) => storage.delete(key),
  } })
  globalThis.fetch = async (url, options = {}) => {
    const call = { url, ...options, method: options.method ?? 'GET' }
    calls.push(call)
    if (call.url.startsWith(chatPath) && !handlesChats) {
      return json(call.method === 'PUT' ? JSON.parse(call.body) : { deleted: true })
    }
    return handle(call, calls)
  }
  t.after(() => {
    globalThis.fetch = originalFetch
    if (storageDescriptor) Object.defineProperty(globalThis, 'localStorage', storageDescriptor)
    else delete globalThis.localStorage
  })
  // Every import gets fresh csrf/verfuegbar module state; no test-only reset API.
  const url = new URL('../src/api/sitzung.js', import.meta.url)
  url.searchParams.set('session-test', String(++importId))
  const session = await import(url.href)
  return { session, calls, storage }
}

const sendPrivate = (headers) => fetch(privatePath, { method: 'POST', headers, body: '{}' })

test('private 401 is returned without creating a session or replaying the private payload', async (t) => {
  const { session, calls } = await sessionHarness(t, (call) => {
    if (call.url === sessionPath) return json({ csrf_token: call.method === 'POST' ? 'renewed' : 'existing' })
    return call.headers['X-CSRF-Token'] === 'existing' ? json({ error: { code: 'not_found' } }, 401) : json({ documents: [] })
  })
  await session.sitzungFuer('owner-a', 'chat-1')
  calls.length = 0
  const response = await session.mitSitzungsToken(sendPrivate, { erneuernBei401: false })
  assert.equal(response.status, 401)
  assert.deepEqual(calls.map((call) => [call.method, call.url]), [['POST', privatePath]])
})

test('public default still renews an expired session once and retries with the new token', async (t) => {
  const publicPath = '/api/v1/tools/search_knowledge'
  const { session, calls } = await sessionHarness(t, (call) => {
    if (call.url === sessionPath) return json({ csrf_token: call.method === 'POST' ? 'renewed' : 'existing' })
    return call.headers['X-CSRF-Token'] === 'existing' ? json({}, 401) : json({ results: [] })
  })
  await session.sitzungFuer('owner-a', 'chat-1')
  calls.length = 0
  const response = await session.mitSitzungsToken((headers) => fetch(publicPath,
    { method: 'POST', headers, body: JSON.stringify({ query: 'Rehabilitation' }) }))
  assert.equal(response.status, 200)
  assert.deepEqual(calls.map((call) => [call.method, call.url]), [
    ['POST', publicPath], ['POST', sessionPath], ['POST', publicPath],
  ])
  assert.equal(calls[2].headers['X-CSRF-Token'], 'renewed')
})

test('private 403 refreshes CSRF once through GET then retries with the refreshed header', async (t) => {
  let sessionReads = 0
  const { session, calls } = await sessionHarness(t, (call) => {
    if (call.url === sessionPath) {
      assert.equal(call.method, 'GET')
      return json({ csrf_token: ++sessionReads === 1 ? 'stale' : 'refreshed' })
    }
    return call.headers['X-CSRF-Token'] === 'stale' ? json({}, 403) : json({ documents: [] })
  })
  await session.sitzungFuer('owner-a', 'chat-1')
  calls.length = 0
  const response = await session.mitSitzungsToken(sendPrivate, { erneuernBei401: false })
  assert.equal(response.status, 200)
  assert.deepEqual(calls.map((call) => [call.method, call.url]), [
    ['POST', privatePath], ['GET', sessionPath], ['POST', privatePath],
  ])
  assert.equal(calls[0].headers['X-CSRF-Token'], 'stale')
  assert.equal(calls[2].headers['X-CSRF-Token'], 'refreshed')
})

test('pruefen validates a same-owner session even with an in-memory token', async (t) => {
  let sessionReads = 0
  const { session, calls } = await sessionHarness(t, (call) => {
    if (call.url === sessionPath) return json({ csrf_token: ++sessionReads === 1 ? 'existing' : 'checked' })
    return json({ documents: [] })
  })
  await session.sitzungFuer('owner-a', 'chat-1')
  calls.length = 0
  await session.sitzungFuer('owner-a', 'chat-1', { pruefen: true })
  assert.deepEqual(calls.map((call) => [call.method, call.url]), [['GET', sessionPath]])
  await session.mitSitzungsToken(sendPrivate, { erneuernBei401: false })
  assert.equal(calls[1].headers['X-CSRF-Token'], 'checked')
})

test('pruefen creates a new expired same-owner session before the explicit private operation', async (t) => {
  let sessionReads = 0
  const { session, calls, storage } = await sessionHarness(t, (call) => {
    if (call.url === sessionPath && call.method === 'GET') {
      return ++sessionReads === 1 ? json({ csrf_token: 'expired' }) : json({}, 401)
    }
    if (call.url === sessionPath && call.method === 'POST') return json({ csrf_token: 'new-session' })
    return json({ documents: [] })
  })
  await session.sitzungFuer('owner-a', 'chat-1')
  calls.length = 0
  await session.sitzungFuer('owner-a', 'chat-1', { pruefen: true })
  assert.deepEqual(calls.map((call) => [call.method, call.url]), [
    ['GET', sessionPath], ['POST', sessionPath], ['PUT', chatPath],
  ])
  assert.equal(storage.get(ownerKey), 'owner-a|chat-1')
  await session.mitSitzungsToken(sendPrivate, { erneuernBei401: false })
  assert.equal(calls[3].headers['X-CSRF-Token'], 'new-session')
})

test('owner change deletes the old session and starts the next before any explicit private call', async (t) => {
  const { session, calls, storage } = await sessionHarness(t, (call) => {
    if (call.url === sessionPath && call.method === 'DELETE') return json({ deleted: true })
    if (call.url === sessionPath) return json({ csrf_token: call.method === 'POST' ? 'owner-b-token' : 'owner-a-token' })
    return json({ documents: [] })
  })
  await session.sitzungFuer('owner-a', 'chat-1')
  calls.length = 0
  await session.sitzungFuer('owner-b', 'chat-1')
  assert.deepEqual(calls.map((call) => [call.method, call.url]), [
    ['DELETE', sessionPath], ['POST', sessionPath], ['PUT', chatPath],
  ])
  assert.equal(calls[0].headers['X-CSRF-Token'], 'owner-a-token')
  assert.equal(calls[2].headers['X-CSRF-Token'], 'owner-b-token')
  assert.equal(storage.get(ownerKey), 'owner-b|chat-1')
  await session.mitSitzungsToken(sendPrivate, { erneuernBei401: false })
  assert.equal(calls[3].headers['X-CSRF-Token'], 'owner-b-token')
})

test('failed deletion on owner change prevents replacement and private operations', async (t) => {
  const { session, calls, storage } = await sessionHarness(t, (call) => {
    if (call.url === sessionPath && call.method === 'DELETE') return json({}, 503)
    return json({ csrf_token: 'owner-a-token' })
  })
  await session.sitzungFuer('owner-a', 'chat-1')
  calls.length = 0
  // Not reported as an AI outage: the chat maps this code to its own message
  await assert.rejects(session.sitzungFuer('owner-b', 'chat-1'),
    (error) => error.status === 503 && error.code === 'session_unavailable')
  assert.deepEqual(calls.map((call) => [call.method, call.url]), [['DELETE', sessionPath]])
  assert.equal(storage.get(ownerKey), 'owner-a|chat-1')
})

test('a new chat of the same account switches the conversation and keeps the session with its documents', async (t) => {
  const { session, calls, storage } = await sessionHarness(t, (call) => {
    if (call.url === sessionPath) return json({ csrf_token: 'existing' })
    return json({ documents: [] })
  })
  await session.sitzungFuer('owner-a', 'chat-1')
  calls.length = 0
  await session.sitzungFuer('owner-a', 'chat-2')
  assert.deepEqual(calls.map((call) => [call.method, call.url]), [['PUT', chatPath]])
  assert.equal(JSON.parse(calls[0].body).chat, 'chat-2')
  assert.equal(calls[0].headers['X-CSRF-Token'], 'existing')
  assert.equal(storage.get(ownerKey), 'owner-a|chat-2')
  // Same chat again: nothing to do
  calls.length = 0
  await session.sitzungFuer('owner-a', 'chat-2')
  assert.deepEqual(calls, [])
})

test('deleting a chat forgets only its conversation, never the session', async (t) => {
  const { session, calls, storage } = await sessionHarness(t, (call) => {
    if (call.url === sessionPath) return json({ csrf_token: 'existing' })
    return json({ documents: [] })
  })
  await session.sitzungFuer('owner-a', 'chat-1')
  calls.length = 0
  await session.chatVergessen('owner-a', 'chat-1')
  assert.deepEqual(calls.map((call) => [call.method, call.url]), [['DELETE', `${chatPath}/chat-1`]])
  assert.equal(storage.get(ownerKey), 'owner-a|')
  // Another account's chat never touches this session
  calls.length = 0
  await session.chatVergessen('owner-b', 'chat-1')
  assert.deepEqual(calls, [])
})

test('an owner value without a chat is treated as a foreign session', async (t) => {
  const { session, calls, storage } = await sessionHarness(t, (call) => {
    if (call.url === sessionPath && call.method === 'DELETE') return json({ deleted: true })
    if (call.url === sessionPath) return json({ csrf_token: 'token' })
    return json({ documents: [] })
  })
  storage.set(ownerKey, 'owner-a')
  await session.sitzungFuer('owner-a', 'chat-1')
  assert.deepEqual(calls.map((call) => [call.method, call.url]), [
    ['GET', sessionPath], ['DELETE', sessionPath], ['POST', sessionPath], ['PUT', chatPath],
  ])
})
