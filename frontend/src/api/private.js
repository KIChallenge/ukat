export const API_BASE = import.meta.env?.VITE_API_BASE ?? ''
const MAX_UPLOAD_BYTES = 15 * 1024 * 1024
const MAX_FIELD_PAGES = 50
const MAX_FORM_FIELDS = 2000

function invalid(message, code = 'invalid_response') {
  return Object.assign(new Error(message), { code })
}

function requestSignal(signal, timeout = 65000) {
  signal?.throwIfAborted()
  const deadline = AbortSignal.timeout(timeout)
  return signal ? AbortSignal.any([signal, deadline]) : deadline
}

async function checkResponse(response) {
  if (response.ok) return response
  const body = await response.json().catch(() => null)
  const messages = { 401: 'Die Demo-Sitzung ist abgelaufen. Bitte öffnen Sie das Gespräch erneut.',
    403: 'Die Sitzung konnte nicht bestätigt werden. Bitte versuchen Sie es erneut.',
    404: 'Das Dokument oder Formular wurde nicht gefunden.', 413: 'Die Datei ist größer als 15 MiB.',
    415: 'Dieses Dateiformat wird nicht unterstützt.', 429: 'Bitte warten Sie kurz und versuchen Sie es erneut.' }
  const error = new Error(messages[response.status] ?? 'Die Anfrage konnte nicht abgeschlossen werden. Bitte versuchen Sie es erneut.')
  error.status = response.status
  if (typeof body?.error?.code === 'string') error.code = body.error.code
  if (typeof body?.error?.retryable === 'boolean') error.retryable = body.error.retryable
  const retryAfter = Number(response.headers.get('Retry-After'))
  if (retryAfter > 0) error.retryAfter = retryAfter
  throw error
}

/** Caller supplies mitSitzungsToken with automatic 401 renewal disabled for private work. */
export function createPrivateApi({ base = '', withToken, fetchImpl = fetch, headers: extraHeaders = {} } = {}) {
  if (typeof withToken !== 'function') throw new TypeError('Die Sitzungsprüfung fehlt.')
  const root = base.replace(/\/$/, '')

  async function send(path, { method = 'POST', body, signal, multipart = false } = {}) {
    const bounded = requestSignal(signal)
    const response = await withToken((tokenHeaders) => {
      bounded.throwIfAborted()
      return fetchImpl(`${root}${path}`, { method, credentials: 'same-origin', signal: bounded,
        headers: { ...(multipart || body === undefined ? {} : { 'Content-Type': 'application/json' }), ...extraHeaders, ...tokenHeaders },
        ...(body === undefined ? {} : { body: multipart ? body : JSON.stringify(body) }) })
    })
    bounded.throwIfAborted()
    return checkResponse(response)
  }

  async function tool(name, arguments_, { signal } = {}) {
    const response = await send(`/api/v1/tools/${name}`, { body: arguments_, signal })
    const result = await response.json().catch(() => { throw invalid('Die Antwort konnte nicht gelesen werden.') })
    if (!result || typeof result !== 'object' || Array.isArray(result)) throw invalid('Die Antwort konnte nicht gelesen werden.')
    return result
  }

  const api = {
    listDocuments: ({ signal } = {}) => tool('list_documents', {}, { signal }),

    async uploadDocument(file, { signal } = {}) {
      signal?.throwIfAborted()
      const knownMime = ['application/pdf', 'image/jpeg', 'image/png'].includes(file?.type)
      const safeExtension = file?.type === '' && /\.(pdf|jpe?g|png)$/i.test(file?.name ?? '')
      if (!file || !(file instanceof Blob) || (!knownMime && !safeExtension)) {
        throw invalid('Bitte wählen Sie eine PDF-, JPEG- oder PNG-Datei.', 'invalid_file')
      }
      if (file.size === 0 || file.size > MAX_UPLOAD_BYTES) {
        throw invalid(file.size === 0 ? 'Die Datei ist leer.' : 'Die Datei ist größer als 15 MiB.', 'invalid_file')
      }
      const form = new FormData()
      const extension = file.name?.split('.').pop().toLowerCase()
      const inferredMime = { pdf: 'application/pdf', jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png' }[extension]
      const upload = knownMime ? file : new File([file], file.name, { type: inferredMime, lastModified: file.lastModified })
      form.append('file', upload)
      const response = await send('/api/v1/documents', { body: form, signal, multipart: true })
      return response.json().catch(() => { throw invalid('Die Upload-Antwort konnte nicht gelesen werden.') })
    },

    extractFacts: (documentId, { signal, factTypes } = {}) => tool('extract_document_facts', {
      document_id: documentId, ...(factTypes ? { fact_types: factTypes } : {}),
    }, { signal }),

    listForms: (filters = {}, { signal } = {}) => tool('list_forms', {
      ...(filters.authority ? { authority: filters.authority } : {}),
      ...(filters.benefit_id ? { benefit_id: filters.benefit_id } : {}),
    }, { signal }),

    getForm: (formId, { signal, view = 'summary', sectionId, fieldOffset } = {}) => tool('get_form', {
      form_id: formId, view, ...(sectionId !== undefined ? { section_id: sectionId } : {}),
      ...(fieldOffset !== undefined ? { field_offset: fieldOffset } : {}),
    }, { signal }),

    async loadFormFields(summary, { signal } = {}) {
      const bounded = requestSignal(signal, 120000)
      if (!summary?.form_id || !Array.isArray(summary.sections) || summary.sections.length > 100) {
        throw invalid('Die Formularabschnitte konnten nicht gelesen werden.')
      }
      const sections = []
      const seenFields = new Set()
      let pages = 0
      for (const section of summary.sections) {
        bounded.throwIfAborted()
        const editable = section.filled_by === 'applicant' && ['applicant', 'representative'].includes(section.subject)
        const fields = []
        if (editable) {
          let offset = 0
          for (;;) {
            if (++pages > MAX_FIELD_PAGES) throw invalid('Das Formular enthält zu viele Feld-Seiten. Bitte versuchen Sie es mit einem anderen Formular.')
            const page = await api.getForm(summary.form_id, { view: 'fields', sectionId: section.section_id,
              fieldOffset: offset, signal: bounded })
            if (!Array.isArray(page.fields) || page.section_id !== section.section_id) {
              throw invalid('Die Formularfelder konnten nicht vollständig gelesen werden.')
            }
            for (const field of page.fields) {
              if (typeof field.field_id !== 'string' || !field.field_id || seenFields.has(field.field_id)
                || seenFields.size >= MAX_FORM_FIELDS) throw invalid('Die Formularfelder sind unvollständig oder doppelt.')
              seenFields.add(field.field_id)
              fields.push({ ...field, section_filled_by: section.filled_by, section_subject: section.subject })
            }
            const next = page.next_field_offset
            if (next === null) break
            if (!Number.isInteger(next) || next <= offset || next !== offset + page.fields.length) {
              throw invalid('Die Feld-Seiten konnten nicht vollständig geladen werden: kein gültiger Fortschritt.')
            }
            offset = next
          }
        }
        sections.push({ ...section, fields, editable })
      }
      return sections
    },

    async createDraft(formId, values, { signal } = {}) {
      signal?.throwIfAborted()
      if (!Array.isArray(values) || values.length > 200 || values.some((value) => !value
        || typeof value.field_id !== 'string' || !value.field_id || value.origin !== 'user_stated'
        || Object.keys(value).some((key) => !['field_id', 'value', 'origin'].includes(key))
        || !(typeof value.value === 'string' && value.value.trim() || typeof value.value === 'boolean'
          || Number.isSafeInteger(value.value))) || new Set(values.map((value) => value.field_id)).size !== values.length) {
        throw invalid('Bitte prüfen Sie die ausdrücklich eingegebenen Formularwerte.', 'invalid_values')
      }
      return tool('prefill_form', { form_id: formId, values, use_profile: false }, { signal })
    },

    async downloadPdf(fileRef, { signal } = {}) {
      const response = await send(`/api/v1/drafts/${encodeURIComponent(fileRef)}/pdf`, { method: 'GET', signal })
      if (response.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase() !== 'application/pdf') {
        throw invalid('Der Download enthält keine PDF-Datei.')
      }
      const blob = await response.blob()
      if (await blob.slice(0, 5).text() !== '%PDF-') throw invalid('Der Download enthält keine gültige PDF-Datei.')
      signal?.throwIfAborted()
      return blob
    },
  }
  return api
}
