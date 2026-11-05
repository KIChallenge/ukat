import test from 'node:test'
import assert from 'node:assert/strict'
import { createPrivateApi } from '../src/api/private.js'

const json = (value, status = 200) => new Response(JSON.stringify(value), {
  status, headers: { 'Content-Type': 'application/json' },
})
function harness(handle = () => json({ ok: true })) {
  const calls = []
  const api = createPrivateApi({ base: '/backend',
    withToken: (send) => send({ 'X-CSRF-Token': 'test-token' }),
    fetchImpl: async (url, options) => { calls.push({ url, ...options }); return handle(url, options) },
  })
  return { api, calls }
}

test('tool calls use JSON, same-origin credentials and injected CSRF transport', async () => {
  const { api, calls } = harness()
  await api.listDocuments()
  await api.extractFacts('doc_1', { factTypes: ['identity'] })
  await api.listForms({ authority: 'pva' })
  await api.getForm('pva_pflegegeld')
  assert.deepEqual(calls.map((c) => [c.url, JSON.parse(c.body)]), [
    ['/backend/api/v1/tools/list_documents', {}],
    ['/backend/api/v1/tools/extract_document_facts', { document_id: 'doc_1', fact_types: ['identity'] }],
    ['/backend/api/v1/tools/list_forms', { authority: 'pva' }],
    ['/backend/api/v1/tools/get_form', { form_id: 'pva_pflegegeld', view: 'summary' }],
  ])
  for (const call of calls) {
    assert.equal(call.method, 'POST')
    assert.equal(call.credentials, 'same-origin')
    assert.equal(call.headers['X-CSRF-Token'], 'test-token')
    assert.equal(call.headers['Content-Type'], 'application/json')
    assert.ok(call.signal instanceof AbortSignal)
  }
})

test('upload sends only the file as FormData without a Content-Type header', async () => {
  const { api, calls } = harness()
  await api.uploadDocument(new File(['%PDF-test'], 'synthetic.pdf', { type: 'application/pdf' }))
  assert.equal(calls[0].url, '/backend/api/v1/documents')
  assert.deepEqual([...calls[0].body.keys()], ['file'])
  assert.equal(calls[0].body.get('file').name, 'synthetic.pdf')
  assert.equal(calls[0].headers['Content-Type'], undefined)
  assert.equal(calls[0].headers['X-CSRF-Token'], 'test-token')
  assert.equal(calls[0].credentials, 'same-origin')
})

test('invalid files are rejected before transport; empty MIME may use a safe extension', async () => {
  const { api, calls } = harness()
  const invalid = [new File([''], 'empty.pdf', { type: 'application/pdf' }),
    new File(['bad'], 'bad.pdf', { type: 'text/html' }),
    new File(['bad'], 'bad.svg'), new File(['bad'], 'bad.pdf.exe'),
    new File([new Uint8Array(15 * 1024 * 1024 + 1)], 'large.pdf', { type: 'application/pdf' })]
  for (const file of invalid) await assert.rejects(api.uploadDocument(file))
  assert.equal(calls.length, 0)
  for (const filename of ['safe.PDF', 'safe.jpg', 'safe.JPEG', 'safe.png']) {
    await api.uploadDocument(new File(['data'], filename))
  }
  await api.uploadDocument(new File(['data'], 'image', { type: 'image/png' }))
  assert.equal(calls.length, 5)
  assert.deepEqual(calls.map((call) => call.body.get('file').type), [
    'application/pdf', 'image/jpeg', 'image/jpeg', 'image/png', 'image/png',
  ])
})

test('fresh drafts send only explicit field values and disable implicit data sources', async () => {
  const { api, calls } = harness()
  const values = [{ field_id: 'Fam.Name', value: 'Synthetic', origin: 'user_stated' }]
  await api.createDraft('pva_pflegegeld', values)
  assert.equal(calls[0].url, '/backend/api/v1/tools/prefill_form')
  assert.deepEqual(JSON.parse(calls[0].body), { form_id: 'pva_pflegegeld', values, use_profile: false })
  await assert.rejects(api.createDraft('pva_pflegegeld', [{ key: 'person.family_name', value: 'Wrong', origin: 'document' }]))
  assert.equal(calls.length, 1)
})

test('field loader follows every page, preserves readonly metadata and never loads institution sections', async () => {
  const summary = { form_id: 'form', sections: [
    { section_id: 'app', title: 'Antrag', filled_by: 'applicant', subject: 'applicant' },
    { section_id: 'rep', title: 'Vertretung', filled_by: 'applicant', subject: 'representative' },
    { section_id: 'doctor', title: 'Ärztlicher Teil', filled_by: 'physician', subject: 'physician' },
  ] }
  const { api, calls } = harness((_url, options) => {
    const request = JSON.parse(options.body)
    const first = request.section_id === 'app' && request.field_offset === 0
    return json({ section_id: request.section_id, fields: [{ field_id: `${request.section_id}_${request.field_offset}`,
      type: 'text', fill_policy: 'auto', subject: request.section_id === 'rep' ? 'representative' : 'applicant',
      health_related: false }], next_field_offset: first ? 1 : null })
  })
  const sections = await api.loadFormFields(summary)
  assert.equal(calls.length, 3)
  assert.deepEqual(calls.map((c) => JSON.parse(c.body).field_offset), [0, 1, 0])
  assert.equal(sections[0].fields.length, 2)
  assert.equal(sections[1].fields[0].subject, 'representative')
  assert.equal(sections[2].editable, false)
  assert.deepEqual(sections[2].fields, [])
  assert.equal(sections[2].title, 'Ärztlicher Teil')
})

test('field pagination rejects repeated offsets instead of looping or hiding remaining fields', async () => {
  const { api, calls } = harness(() => json({ section_id: 'app', fields: [], next_field_offset: 0 }))
  await assert.rejects(api.loadFormFields({ form_id: 'form', sections: [
    { section_id: 'app', filled_by: 'applicant', subject: 'applicant' },
  ] }), /Seiten|Felder|Fortschritt/)
  assert.equal(calls.length, 1)
})

test('field pagination has a total request cap even if the server keeps making progress', async () => {
  const { api, calls } = harness((_url, options) => {
    const offset = JSON.parse(options.body).field_offset
    return json({ section_id: 'app', fields: [{ field_id: `field_${offset}` }], next_field_offset: offset + 1 })
  })
  await assert.rejects(api.loadFormFields({ form_id: 'form', sections: [
    { section_id: 'app', filled_by: 'applicant', subject: 'applicant' },
  ] }), /Felder|Seiten/)
  assert.ok(calls.length <= 50)
})

test('PDF downloads require the PDF media type and magic and return a Blob', async () => {
  const { api, calls } = harness(() => new Response('%PDF-1.7\nsynthetic', { headers: { 'Content-Type': 'application/pdf' } }))
  const blob = await api.downloadPdf('opaque draft/ref')
  assert.ok(blob instanceof Blob)
  assert.ok((await blob.text()).startsWith('%PDF-'))
  assert.equal(calls[0].url, '/backend/api/v1/drafts/opaque%20draft%2Fref/pdf')
  assert.equal(calls[0].credentials, 'same-origin')
  for (const [body, type] of [['%PDF-1.7', 'text/html'], ['<html>error</html>', 'application/pdf']]) {
    const bad = harness(() => new Response(body, { headers: { 'Content-Type': type } })).api
    await assert.rejects(bad.downloadPdf('draft'), /PDF/)
  }
})

test('HTTP and malformed JSON errors preserve status/code without reflecting private server text', async () => {
  const { api } = harness(() => json({ error: { code: 'not_found', message: 'PrivateSurname', retryable: false } }, 404))
  await assert.rejects(api.listDocuments(), (error) => error.status === 404 && error.code === 'not_found'
    && error.retryable === false && !error.message.includes('PrivateSurname'))
  const bad = harness(() => new Response('{', { headers: { 'Content-Type': 'application/json' } })).api
  await assert.rejects(bad.listDocuments(), (error) => error.code === 'invalid_response')
})

test('every operation respects an already aborted caller signal before transport', async () => {
  const { api, calls } = harness()
  const controller = new AbortController()
  controller.abort()
  const options = { signal: controller.signal }
  const tasks = [() => api.listDocuments(options), () => api.uploadDocument(new File(['x'], 'file.pdf'), options),
    () => api.extractFacts('doc', options), () => api.listForms({}, options), () => api.getForm('form', options),
    () => api.loadFormFields({ form_id: 'form', sections: [] }, options),
    () => api.createDraft('form', [], options), () => api.downloadPdf('draft', options)]
  for (const task of tasks) await assert.rejects(task(), { name: 'AbortError' })
  assert.equal(calls.length, 0)
})

test('caller cancellation aborts an in-flight request', async () => {
  let sentSignal
  const api = createPrivateApi({ withToken: (send) => send({}), fetchImpl: (_url, { signal }) => {
    sentSignal = signal
    return new Promise((_resolve, reject) => signal.addEventListener('abort', () => reject(signal.reason), { once: true }))
  } })
  const controller = new AbortController()
  const pending = api.listDocuments({ signal: controller.signal })
  controller.abort()
  await assert.rejects(pending, { name: 'AbortError' })
  assert.equal(sentSignal.aborted, true)
})
