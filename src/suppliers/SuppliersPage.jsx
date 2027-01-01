import React, { useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, Plus, Search } from 'lucide-react'
import { Badge, PageHeader } from '../components'
import { createSupplier, getSupplier, listSuppliers, supplierError, supplierPayload, updateSupplier } from './api'

const PAGE_SIZE = 20
const blank = { name: '', category: '', lead_days: '', score: '' }

export function SupplierDirectory({ page, loading, error, canManage, onOpen, onPage, retry }) {
  if (loading) return <div className="empty-state" role="status">Loading suppliers…</div>
  if (error) return <div className="dashboard-error" role="alert">{error}<button className="button secondary" onClick={retry}>Try again</button></div>
  if (!page) return null
  return <>
    {page.items.length ? <div className="table-scroll"><table>
      <thead><tr><th>Supplier</th><th>Category</th><th>Lead time</th><th>Performance</th><th>Status</th><th>Actions</th></tr></thead>
      <tbody>{page.items.map((supplier) => <tr key={supplier.id}>
        <td className="table-strong">{supplier.name}<small className="supplier-id">ID {supplier.id}</small></td>
        <td>{supplier.category}</td><td>{supplier.lead_days == null ? '—' : `${supplier.lead_days} days`}</td>
        <td>{supplier.score == null ? '—' : `${supplier.score}%`}</td>
        <td><Badge tone={supplier.status === 'active' ? 'low' : 'neutral'}>{supplier.status === 'active' ? 'Active' : 'Inactive'}</Badge></td>
        <td><div className="supplier-actions"><button className="text-link" onClick={() => onOpen('view', supplier.id)}>View</button>
          {canManage && <button className="text-link" onClick={() => onOpen('edit', supplier.id)}>Edit</button>}
          {canManage && supplier.status === 'active' && <button className="text-link" onClick={() => onOpen('deactivate', supplier.id)}>Deactivate</button>}</div></td>
      </tr>)}</tbody>
    </table></div> : <div className="empty-state">No suppliers match this workspace or filter.</div>}
    <div className="supplier-pagination">
      <span>{page.total ? `${page.offset + 1}–${Math.min(page.offset + page.items.length, page.total)} of ${page.total}` : '0 suppliers'}</span>
      <div className="supplier-actions">
        <button className="button secondary" disabled={page.offset === 0} onClick={() => onPage(Math.max(0, page.offset - PAGE_SIZE))}><ChevronLeft size={15} /> Previous</button>
        <button className="button secondary" disabled={page.offset + page.limit >= page.total} onClick={() => onPage(page.offset + PAGE_SIZE)}>Next <ChevronRight size={15} /></button>
      </div>
    </div>
  </>
}

function SupplierDialog({ workspaceId, initialMode, id, canManage, close, saved }) {
  const [mode, setMode] = useState(initialMode)
  const [record, setRecord] = useState(null)
  const [fields, setFields] = useState(blank)
  const [loading, setLoading] = useState(Boolean(id))
  const [error, setError] = useState('')
  const [loadFailed, setLoadFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [pending, setPending] = useState(false)
  const submitting = useRef(false)
  const dialog = useRef(null)
  const closeRef = useRef(close)
  closeRef.current = close
  const pendingRef = useRef(pending)
  pendingRef.current = pending

  useEffect(() => {
    const previous = document.activeElement
    dialog.current?.focus()
    function key(e) {
      if (e.key === 'Escape' && !pendingRef.current) closeRef.current()
      if (e.key !== 'Tab') return
      const elements = [...(dialog.current?.querySelectorAll('button:not(:disabled), input:not(:disabled), select:not(:disabled)') || [])]
      if (!elements.length) { e.preventDefault(); return }
      const first = elements[0], last = elements[elements.length - 1]
      if (e.shiftKey && (document.activeElement === first || document.activeElement === dialog.current)) { e.preventDefault(); last.focus() }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus() }
    }
    document.addEventListener('keydown', key)
    return () => { document.removeEventListener('keydown', key); previous?.focus?.() }
  }, [])

  useEffect(() => {
    if (!id) return
    const controller = new AbortController()
    setLoading(true); setError(''); setLoadFailed(false)
    getSupplier(workspaceId, id, controller.signal).then((item) => {
      if (controller.signal.aborted) return
      setRecord(item)
      setFields({ name: item.name, category: item.category, lead_days: item.lead_days ?? '', score: item.score ?? '' })
    }).catch((failure) => {
      if (!controller.signal.aborted) { setError(supplierError(failure)); setLoadFailed(true) }
    }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [workspaceId, id, attempt])

  function changeMode(next) {
    setError('')
    if (next === 'edit' && record) setFields({ name: record.name, category: record.category, lead_days: record.lead_days ?? '', score: record.score ?? '' })
    setMode(next)
  }
  async function submit(e) {
    e.preventDefault()
    if (!canManage || submitting.current) return
    let payload
    try { payload = mode === 'deactivate' ? { status: 'inactive' } : supplierPayload(fields) }
    catch (failure) { setError(failure.message); return }
    submitting.current = true
    setPending(true); setError('')
    try {
      if (mode === 'create') await createSupplier(workspaceId, payload)
      else await updateSupplier(workspaceId, id, payload)
      saved(mode === 'deactivate' ? 'Supplier deactivated. Historical records are preserved.' : 'Supplier saved.')
    } catch (failure) { setError(supplierError(failure)) }
    finally { submitting.current = false; setPending(false) }
  }
  const title = { create: 'Add supplier', view: 'Supplier details', edit: 'Edit supplier', deactivate: 'Deactivate supplier' }[mode]
  return <div className="modal-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget && !pending) close() }}>
    <section className="modal" role="dialog" aria-modal="true" aria-label={title} tabIndex={-1} ref={dialog}>
      <div className="modal-head"><h2>{title}</h2><button className="button secondary" disabled={pending} onClick={close}>Close</button></div>
      {loading ? <p className="empty-state" role="status">Loading supplier…</p> : <>
        {error && <div className="dashboard-error" role="alert">{error}{loadFailed && <button className="button secondary" onClick={() => setAttempt((n) => n + 1)}>Try again</button>}</div>}
        {!loadFailed && mode === 'view' && record && <>
          <dl className="detail-list">{[['Name', record.name], ['Category', record.category], ['Status', record.status],
            ['Lead time', record.lead_days == null ? 'Not provided' : `${record.lead_days} days`],
            ['Performance', record.score == null ? 'Not provided' : `${record.score}%`]].map(([label, value]) =>
            <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
          {canManage && <div className="supplier-actions"><button className="button secondary" onClick={() => changeMode('edit')}>Edit</button>
            {record.status === 'active' && <button className="button secondary" onClick={() => changeMode('deactivate')}>Deactivate</button>}</div>}
        </>}
        {!loadFailed && canManage && (mode === 'create' || mode === 'edit') && <form onSubmit={submit}>
          {[['name', 'Supplier name', 160], ['category', 'Category', 120]].map(([key, label, max]) => <label className="field" key={key}>{label}
            <input required maxLength={max} value={fields[key]} onChange={(e) => setFields({ ...fields, [key]: e.target.value })} /></label>)}
          {[['lead_days', 'Lead time (days)', 3650], ['score', 'Performance score (%)', 100]].map(([key, label, max]) => <label className="field" key={key}>{label} (optional)
            <input type="number" min="0" max={max} step="1" value={fields[key]} onChange={(e) => setFields({ ...fields, [key]: e.target.value })} /></label>)}
          <button className="button primary" disabled={pending} type="submit">{pending ? 'Saving…' : 'Save supplier'}</button>
        </form>}
        {!loadFailed && canManage && mode === 'deactivate' && record && <form onSubmit={submit}>
          <p className="muted">Deactivate {record.name}? Historical quotations and orders will remain available.</p>
          <div className="supplier-actions spaced"><button type="submit" className="button primary" disabled={pending}>{pending ? 'Deactivating…' : 'Confirm deactivation'}</button>
            <button type="button" className="button secondary" disabled={pending} onClick={() => changeMode('view')}>Cancel</button></div>
        </form>}
      </>}
    </section>
  </div>
}

export function SuppliersPage({ workspaceId, canManage }) {
  const [filters, setFilters] = useState({ q: '', category: '', status: '', offset: 0 })
  const [part, setPart] = useState({ loading: true })
  const [revision, setRevision] = useState(0)
  const [dialog, setDialog] = useState(null)
  const [notice, setNotice] = useState('')
  function change(key, value) { setFilters((previous) => ({ ...previous, [key]: value, offset: 0 })) }
  useEffect(() => {
    const controller = new AbortController()
    setPart({ loading: true })
    const timer = setTimeout(() => {
      listSuppliers(workspaceId, { ...filters, limit: PAGE_SIZE }, controller.signal).then((page) => {
        if (controller.signal.aborted) return
        if (page.offset > 0 && page.offset >= page.total) {
          setFilters((previous) => ({ ...previous, offset: Math.max(0, Math.ceil(page.total / PAGE_SIZE - 1) * PAGE_SIZE) }))
        } else setPart({ page })
      }).catch((failure) => { if (!controller.signal.aborted) setPart({ error: supplierError(failure) }) })
    }, 250)
    return () => { clearTimeout(timer); controller.abort() }
  }, [workspaceId, filters, revision])
  function saved(message) { setDialog(null); setNotice(message); setRevision((n) => n + 1) }
  return <>
    <PageHeader eyebrow="WORKSPACE" title="Supplier management" description="Manage suppliers in your current workspace.">
      {canManage && <button className="button primary" onClick={() => setDialog({ mode: 'create' })}><Plus size={17} /> Add supplier</button>}
    </PageHeader>
    {notice && <p className="supplier-notice" role="status">{notice}</p>}
    <section className="panel"><div className="panel-heading"><div><h2>Supplier directory</h2>
      <p>{part.page ? `${part.page.total} matching suppliers` : 'Workspace suppliers'}</p></div></div>
      <div className="filter-bar">
        <label className="inline-search"><Search size={17} /><input aria-label="Search suppliers by name" placeholder="Search suppliers" maxLength={160} value={filters.q} onChange={(e) => change('q', e.target.value)} /></label>
        <input className="plain-select" aria-label="Filter by exact category" placeholder="Exact category" maxLength={120} value={filters.category} onChange={(e) => change('category', e.target.value)} />
        <select className="plain-select" aria-label="Filter by status" value={filters.status} onChange={(e) => change('status', e.target.value)}>
          <option value="">All statuses</option><option value="active">Active</option><option value="inactive">Inactive</option>
        </select>
      </div>
      <SupplierDirectory {...part} canManage={canManage} onOpen={(mode, id) => setDialog({ mode, id })}
        onPage={(offset) => setFilters((previous) => ({ ...previous, offset }))} retry={() => setRevision((n) => n + 1)} />
    </section>
    {dialog && <SupplierDialog workspaceId={workspaceId} initialMode={dialog.mode} id={dialog.id} canManage={canManage}
      close={() => setDialog(null)} saved={saved} />}
  </>
}
