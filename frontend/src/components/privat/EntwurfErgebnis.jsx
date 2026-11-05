import { useEffect, useRef, useState } from 'react'
import { displayFieldValue, fieldLabel } from './FormularFeld.jsx'

const ROLES = { applicant: 'antragstellende Person', representative: 'vertretende Person', physician: 'Ärztin oder Arzt', institution: 'zuständige Stelle' }
const array = (value) => Array.isArray(value) ? value : []

function ErgebnisListe({ title, items, children, initiallyOpen = false }) {
  return <details className="entwurf-liste" open={initiallyOpen || undefined}>
    <summary>{title} <span>{items.length}</span></summary>
    {items.length ? <ul>{items.map((item, index) => <li key={`${item.field_id ?? item.key ?? item.section_id ?? ''}-${index}`}>{children(item)}</li>)}</ul>
      : <p className="formular-hinweis">Keine Einträge.</p>}
  </details>
}

export default function EntwurfErgebnis({ draft, fields = [], extraMissing = [], busy = false, onDownload, onEdit, onAdopt }) {
  const [url, setUrl] = useState(null)
  const [downloadError, setDownloadError] = useState('')
  const linkRef = useRef(null)
  const urlRef = useRef(null)
  const mounted = useRef(false)
  useEffect(() => {
    mounted.current = true
    return () => { mounted.current = false; if (urlRef.current) URL.revokeObjectURL(urlRef.current) }
  }, [])
  const lookup = new Map(fields.map((field) => [field.field_id, field]))
  const filled = array(draft.filled), needs = array(draft.needs_confirmation), conflicts = array(draft.conflicts), rejected = array(draft.rejected)
  const missing = [...array(draft.missing_required), ...extraMissing.filter((item) => !array(draft.missing_required).some((other) => other.field_id === item.field_id))]
  const incomplete = draft.status !== 'ready_for_review' || missing.length > 0 || needs.length > 0 || conflicts.length > 0 || rejected.length > 0
  const filename = `${String(draft.form_id || 'formular').replace(/[^a-zA-Z0-9_-]/g, '-')}-entwurf.pdf`
  const value = (item) => displayFieldValue(lookup.get(item.field_id), item.value)
  const label = (item) => lookup.has(item.field_id) ? fieldLabel(lookup.get(item.field_id)) : item.label || item.key || 'Formularangabe'

  async function download() {
    if (busy) return
    setDownloadError('')
    try {
      const blob = await onDownload(draft.file.file_ref)
      if (!mounted.current) return
      const next = URL.createObjectURL(blob)
      if (urlRef.current) URL.revokeObjectURL(urlRef.current)
      urlRef.current = next
      setUrl(next)
      // The visible link remains available if the browser blocks the automatic click.
      requestAnimationFrame(() => { if (mounted.current) linkRef.current?.click() })
    } catch (error) {
      if (mounted.current && error?.name !== 'AbortError') setDownloadError(error?.name === 'TimeoutError' ? 'Der PDF-Download hat zu lange gedauert. Bitte erneut versuchen.' : error.message || 'Das PDF konnte nicht geladen werden.')
    }
  }

  return <section className="entwurf-ergebnis" aria-label="Ergebnis des PDF-Entwurfs">
    <div className={`entwurf-status${incomplete ? ' entwurf-status--offen' : ''}`} role="status">
      <h3>{incomplete ? 'Unvollständiger PDF-Entwurf' : 'PDF-Entwurf zur weiteren Prüfung'}</h3>
      <p>{incomplete ? 'Der Entwurf enthält noch offene oder zu prüfende Angaben. Diese bleiben auch nach dem Download offen.' : 'Die erforderlichen Angaben der antragstellenden Person sind eingetragen. Bitte prüfen Sie das gesamte PDF.'}</p>
      <p>Es wurde nichts unterschrieben oder eingereicht.</p>
    </div>
    <ErgebnisListe title="Eingetragene Werte" items={filled}>{(item) => <><strong>{label(item)}</strong>: {value(item)}</>}</ErgebnisListe>
    <ErgebnisListe title="Fehlende Pflichtangaben" items={missing} initiallyOpen={missing.length > 0}>{(item) => <>
      <strong>{label(item)}</strong>{item.ask && <p>{item.ask}</p>}
      {lookup.has(item.field_id) && <button type="button" className="knopf knopf--text" disabled={busy} onClick={() => onEdit(item.field_id)}>Feld bearbeiten</button>}
    </>}</ErgebnisListe>
    <ErgebnisListe title="Werte noch ausdrücklich bestätigen" items={needs} initiallyOpen={needs.length > 0}>{(item) => <>
      <strong>{label(item)}</strong>: {value(item)}
      <p className="formular-hinweis">Dieser Wert steht bereits im PDF, ist aber noch nicht von Ihnen bestätigt. Übernehmen oder korrigieren Sie ihn im Formular und erstellen Sie den Entwurf erneut.</p>
      {lookup.has(item.field_id) && <button type="button" className="knopf knopf--text" disabled={busy} onClick={() => onAdopt(item.field_id, item.value)}>Diesen Wert im Formular prüfen</button>}
    </>}</ErgebnisListe>
    <ErgebnisListe title="Widersprüchliche Angaben" items={conflicts} initiallyOpen={conflicts.length > 0}>{(item) => <>
      <strong>{label(item)}</strong>
      <ul>{array(item.candidates).map((candidate, index) => <li key={index}>{displayFieldValue(lookup.get(item.field_id), candidate.value)}
        {lookup.has(item.field_id) && <button type="button" className="knopf knopf--text" disabled={busy} onClick={() => onAdopt(item.field_id, candidate.value)}>Diesen Wert im Formular prüfen</button>}</li>)}</ul>
    </>}</ErgebnisListe>
    <ErgebnisListe title="Nicht übernommene Angaben" items={rejected} initiallyOpen={rejected.length > 0}>{(item) => <>
      <strong>{label(item)}</strong><p>{item.message}</p>
      {lookup.has(item.field_id) && <button type="button" className="knopf knopf--text" disabled={busy} onClick={() => onEdit(item.field_id)}>Feld bearbeiten</button>}
    </>}</ErgebnisListe>
    <ErgebnisListe title="Von anderen Personen auszufüllen" items={array(draft.left_for_others)}>{(item) => <>
      <strong>{item.title}</strong><span className="formular-hinweis"> · {ROLES[item.filled_by] || 'im Originalformular auszufüllen'}</span>
    </>}</ErgebnisListe>
    <div className="entwurf-download">
      <button type="button" className="knopf" disabled={busy} onClick={download}>{busy ? 'Bitte warten …' : incomplete ? 'Unvollständigen Entwurf herunterladen' : 'PDF-Entwurf herunterladen'}</button>
      {url && <a className="formular-download-link" ref={linkRef} href={url} download={filename}>PDF erneut herunterladen</a>}
      <p className="formular-hinweis">{filename} · Nur ein Entwurf. Unterschriften und weitere Angaben erfolgen im Originalformular.</p>
      {downloadError && <p className="formular-fehler" role="alert">{downloadError}</p>}
    </div>
  </section>
}
