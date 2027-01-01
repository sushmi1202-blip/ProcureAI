import React, { useEffect, useRef, useState } from 'react'
import { ArrowDownToLine, ChevronLeft, ChevronRight, UploadCloud } from 'lucide-react'
import { Badge, PageHeader } from '../components'
import { downloadCsv } from '../data'
import { bomError, getBom, importBom, listBoms, previewBom, validateBomFile } from './api'

const PAGE_SIZE = 20

function MaterialTable({ rows }) {
  return <div className="table-scroll bom-table"><table><thead><tr><th>Row</th><th>Material</th><th>Quantity</th><th>Unit</th></tr></thead>
    <tbody>{rows.map((row, index) => <tr key={row.row ?? row.id ?? index}><td>{row.row ?? index + 1}</td>
      <td className="table-strong">{row.name}</td><td>{row.quantity}</td><td>{row.unit}</td></tr>)}</tbody></table></div>
}

function BomDetails({ workspaceId, id, close }) {
  const [part, setPart] = useState({ loading: true })
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setPart({ loading: true })
    getBom(workspaceId, id, controller.signal).then((data) => {
      if (!controller.signal.aborted) setPart({ data })
    }).catch((error) => { if (!controller.signal.aborted) setPart({ error: bomError(error) }) })
    return () => controller.abort()
  }, [workspaceId, id, attempt])
  return <section className="panel spaced">
    <div className="panel-heading"><div><h2>{part.data?.name || 'BOM details'}</h2><p>Stored material items</p></div>
      <button className="button secondary" onClick={close}>Close details</button></div>
    {part.loading ? <div className="empty-state" role="status">Loading BOM details…</div>
      : part.error ? <div className="dashboard-error" role="alert">{part.error}<button className="button secondary" onClick={() => setAttempt((n) => n + 1)}>Try again</button></div>
        : part.data.items.length ? <MaterialTable rows={part.data.items} /> : <div className="empty-state">No items in this BOM.</div>}
  </section>
}

export function BomList({ part, onOpen, onPage, retry }) {
  if (part.loading) return <div className="empty-state" role="status">Loading BOMs…</div>
  if (part.error) return <div className="dashboard-error" role="alert">{part.error}<button className="button secondary" onClick={retry}>Try again</button></div>
  const page = part.data
  if (!page) return null
  return <>
    {page.items.length ? <div className="table-scroll"><table><thead><tr><th>BOM name</th><th>File</th><th>Items</th><th>Created</th><th>Action</th></tr></thead>
      <tbody>{page.items.map((bom) => <tr key={bom.id}><td className="table-strong">{bom.name}</td><td>{bom.filename || '—'}</td>
        <td>{bom.item_count}</td><td>{new Date(bom.created_at).toLocaleDateString()}</td>
        <td><button className="text-link" onClick={() => onOpen(bom.id)}>View details <ChevronRight size={15} /></button></td></tr>)}</tbody>
    </table></div> : <div className="empty-state">No BOMs have been imported in this workspace.</div>}
    <div className="supplier-pagination"><span>{page.total ? `${page.offset + 1}–${Math.min(page.offset + page.items.length, page.total)} of ${page.total}` : '0 BOMs'}</span>
      <div className="supplier-actions"><button className="button secondary" disabled={!page.offset} onClick={() => onPage(Math.max(0, page.offset - PAGE_SIZE))}><ChevronLeft size={15} /> Previous</button>
        <button className="button secondary" disabled={page.offset + page.limit >= page.total} onClick={() => onPage(page.offset + PAGE_SIZE)}>Next <ChevronRight size={15} /></button></div>
    </div>
  </>
}

export function BomPage({ workspaceId, canWrite }) {
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)
  const [name, setName] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')
  const [inputKey, setInputKey] = useState(0)
  const [dragging, setDragging] = useState(false)
  const [offset, setOffset] = useState(0)
  const [revision, setRevision] = useState(0)
  const [part, setPart] = useState({ loading: true })
  const [selectedId, setSelectedId] = useState(null)
  const pending = useRef(false)

  useEffect(() => {
    const controller = new AbortController()
    setPart({ loading: true })
    listBoms(workspaceId, offset, PAGE_SIZE, controller.signal).then((page) => {
      if (controller.signal.aborted) return
      if (page.offset > 0 && page.offset >= page.total) setOffset(Math.max(0, Math.ceil(page.total / PAGE_SIZE - 1) * PAGE_SIZE))
      else setPart({ data: page })
    }).catch((failure) => { if (!controller.signal.aborted) setPart({ error: bomError(failure) }) })
    return () => controller.abort()
  }, [workspaceId, offset, revision])

  function selectFile(selected) {
    if (pending.current || !selected || !canWrite) return
    setPreview(null); setMessage(''); setError('')
    const failure = validateBomFile(selected)
    if (failure) { setFile(null); setError(failure); return }
    setFile(selected)
    setName(selected.name.replace(/\.[^.]+$/, '').slice(0, 160))
  }

  async function runPreview() {
    if (!canWrite || !file || pending.current) return
    pending.current = true; setBusy('preview'); setError(''); setMessage(''); setPreview(null)
    try { setPreview(await previewBom(workspaceId, file)) }
    catch (failure) { setError(bomError(failure)) }
    finally { pending.current = false; setBusy('') }
  }

  async function confirmImport(e) {
    e.preventDefault()
    if (!canWrite || pending.current || !preview?.valid || !preview.preview_token || !name.trim()) return
    if (preview.expires_at && new Date(preview.expires_at).getTime() <= Date.now()) {
      setPreview(null); setError('This preview has expired. Preview the file again.'); return
    }
    pending.current = true; setBusy('import'); setError(''); setMessage('')
    try {
      const result = await importBom(workspaceId, name, preview.preview_token)
      setMessage(`BOM imported: ${result.name}`)
      setPreview(null); setFile(null); setName(''); setInputKey((n) => n + 1)
      setOffset(0); setRevision((n) => n + 1); setSelectedId(null)
    } catch (failure) {
      setError(failure?.status === 0 ? 'Import could not be confirmed. Check the BOM list before previewing and trying again.' : bomError(failure))
      setPreview(null)
      setRevision((n) => n + 1)
    } finally { pending.current = false; setBusy('') }
  }

  return <>
    <PageHeader eyebrow="WORKSPACE" title="BOM upload" description="Preview and import a bill of materials.">
      <button className="button secondary" onClick={() => downloadCsv('bom-template.csv', [{ name: 'Demo bracket', quantity: 12, unit: 'pcs' }])}>
        <ArrowDownToLine size={17} /> Download template</button>
    </PageHeader>
    <section className="panel padded">
      {canWrite ? <>
        <div className={`drop-zone ${dragging ? 'dragging' : ''}`}
          onDragOver={(e) => { e.preventDefault(); if (!pending.current) setDragging(true) }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => { e.preventDefault(); setDragging(false); selectFile(e.dataTransfer.files[0]) }}>
          <div className="upload-icon"><UploadCloud size={26} /></div><h2>Upload a bill of materials</h2>
          <p>Drag and drop a CSV or XLSX file, or browse your files.</p>
          <label className={`button primary file-label ${busy ? 'is-disabled' : ''}`}>Browse files
            <input key={inputKey} type="file" accept=".csv,.xlsx" disabled={Boolean(busy)}
              onChange={(e) => { selectFile(e.target.files[0]); e.target.value = '' }} /></label>
          <small>CSV or XLSX · Up to 5 MB · name, quantity, unit (optional)</small>
        </div>
        {file && <div className="supplier-actions spaced"><span>{file.name}</span>
          {!preview && <button className="button secondary" disabled={Boolean(busy)} onClick={runPreview}>{busy === 'preview' ? 'Validating…' : 'Preview file'}</button>}</div>}
      </> : <p className="muted">Your role can view BOMs. Admin and Buyer roles can upload and import files.</p>}
      {error && <p className="dashboard-error" role="alert">{error}</p>}
      {message && <p className="supplier-notice" role="status">{message}</p>}
      {busy && <p className="muted" role="status">{busy === 'preview' ? 'Uploading and validating…' : 'Importing BOM…'}</p>}
    </section>
    {preview && <section className="panel spaced">
      <div className="panel-heading"><div><h2>Material preview</h2><p>{preview.filename} · {preview.rows.length} valid rows</p></div>
        <Badge tone={preview.valid ? 'low' : 'high'}>{preview.valid ? 'Valid' : 'Needs correction'}</Badge></div>
      {preview.errors.length > 0 && <div className="bom-errors" role="alert"><strong>Validation errors</strong>
        <ul>{preview.errors.map((entry, index) => <li key={index}>Row {entry.row}, {entry.field} · {entry.message}</li>)}</ul>
        {preview.errors_truncated && <p>Additional errors were omitted. Correct the file and preview it again.</p>}</div>}
      {preview.rows.length > 0 && <MaterialTable rows={preview.rows} />}
      {preview.valid && <form className="bom-import-form" onSubmit={confirmImport}>
        <label className="field">BOM name<input required maxLength={160} value={name} disabled={Boolean(busy)} onChange={(e) => setName(e.target.value)} /></label>
        <button className="button primary" disabled={Boolean(busy) || !name.trim()} type="submit">{busy === 'import' ? 'Importing…' : 'Confirm import'}</button>
      </form>}
    </section>}
    <section className="panel spaced"><div className="panel-heading"><div><h2>Imported BOMs</h2><p>Records in this workspace</p></div></div>
      <BomList part={part} onOpen={setSelectedId} onPage={setOffset} retry={() => setRevision((n) => n + 1)} />
    </section>
    {selectedId && <BomDetails key={selectedId} workspaceId={workspaceId} id={selectedId} close={() => setSelectedId(null)} />}
    <div className="page-foot">Uploaded material information has not been independently verified.</div>
  </>
}
