import React, { useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, Plus, Search } from 'lucide-react'
import { Badge, PageHeader } from '../components'
import { downloadCsv } from '../data'
import { getSupplier, listSuppliers } from '../suppliers/api'
import { getBom, listBoms } from '../boms/api'
import {
  changeQuotationStatus, createQuotation, currencies, formatMoney, getQuotation, listQuotations,
  minorToPrice, quoteError, quotePayload, transitions, updateQuotation,
} from './api'

const SIZE = 20
const blankLine = () => ({ description: '', quantity: '', unit: 'pcs', price: '', bom_item_id: null })
const label = (value) => String(value || '').replaceAll('_', ' ').replace(/\b\w/g, (c) => c.toUpperCase())
const today = () => {
  const date = new Date()
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
}
const dateLabel = (value) => value ? new Date(`${value}T12:00:00`).toLocaleDateString() : '—'

function RecordPicker({ kind, workspaceId, value, onChange }) {
  const [query, setQuery] = useState('')
  const [offset, setOffset] = useState(0)
  const [part, setPart] = useState({ loading: true })
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setPart({ loading: true })
    const timer = setTimeout(() => {
      const request = kind === 'supplier'
        ? listSuppliers(workspaceId, { q: query, status: 'active', offset, limit: SIZE }, controller.signal)
        : listBoms(workspaceId, offset, SIZE, controller.signal)
      request.then((data) => { if (!controller.signal.aborted) setPart({ data }) })
        .catch((error) => { if (!controller.signal.aborted) setPart({ error: quoteError(error) }) })
    }, 200)
    return () => { clearTimeout(timer); controller.abort() }
  }, [kind, workspaceId, query, offset, attempt])
  return <div className="quote-picker">
    {kind === 'supplier' && <label className="field">Find active supplier<input value={query} maxLength={160} onChange={(e) => { setQuery(e.target.value); setOffset(0) }} /></label>}
    <label className="field">{kind === 'supplier' ? 'Supplier' : 'BOM (optional)'}
      <select className="plain-select" value={value || ''} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}>
        <option value="">{kind === 'supplier' ? 'Select supplier' : 'No linked BOM'}</option>
        {value && !part.data?.items.some((item) => item.id === value) && <option value={value}>Selected ID {value}</option>}
        {part.data?.items.map((item) => <option key={item.id} value={item.id}>{item.name} · ID {item.id}</option>)}
      </select></label>
    {part.loading && <small role="status">Loading choices…</small>}
    {part.error && <p role="alert">{part.error} <button type="button" className="text-link" onClick={() => setAttempt((n) => n + 1)}>Retry</button></p>}
    {part.data && <div className="supplier-actions">
      <button type="button" className="button secondary" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - SIZE))}>Previous</button>
      <button type="button" className="button secondary" disabled={offset + SIZE >= part.data.total} onClick={() => setOffset(offset + SIZE)}>Next</button>
    </div>}
  </div>
}

function QuoteForm({ workspaceId, initial, onCancel, onSaved }) {
  const editing = Boolean(initial)
  const [fields, setFields] = useState(() => initial ? {
    reference: initial.reference, supplier_id: initial.supplier_id, bom_id: initial.bom_id,
    currency: initial.currency, date: initial.date, valid_until: initial.valid_until || '',
    items: initial.items.map((item) => ({ description: item.description, quantity: item.quantity,
      unit: item.unit, price: minorToPrice(item.unit_price_minor), bom_item_id: item.bom_item_id })),
  } : { reference: '', supplier_id: null, bom_id: null, currency: 'USD', date: today(), valid_until: '', items: [blankLine()] })
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const [bom, setBom] = useState(null)
  const [bomError, setBomError] = useState('')
  const [linkId, setLinkId] = useState('')
  const submitting = useRef(false)
  useEffect(() => {
    setBom(null); setBomError(''); setLinkId('')
    if (!fields.bom_id) return
    const controller = new AbortController()
    getBom(workspaceId, fields.bom_id, controller.signal).then((data) => {
      if (!controller.signal.aborted) setBom(data)
    }).catch(() => { if (!controller.signal.aborted) setBomError('BOM items could not be loaded. Existing links are preserved.') })
    return () => controller.abort()
  }, [workspaceId, fields.bom_id])
  function field(key, value) { setFields((old) => ({ ...old, [key]: value })) }
  function line(index, key, value) {
    setFields((old) => ({ ...old, items: old.items.map((item, i) => i === index ? { ...item, [key]: value } : item) }))
  }
  function addLinked() {
    const item = bom?.items.find((entry) => entry.id === Number(linkId))
    if (!item || fields.items.length >= 500 || fields.items.some((entry) => entry.bom_item_id === item.id)) return
    setFields((old) => ({ ...old, items: [...old.items, { description: item.name, quantity: item.quantity,
      unit: item.unit, price: '', bom_item_id: item.id }] }))
    setLinkId('')
  }
  async function submit(e) {
    e.preventDefault()
    if (submitting.current) return
    let payload
    try { payload = quotePayload(fields, editing) } catch (failure) { setError(failure.message); return }
    submitting.current = true; setPending(true); setError('')
    try {
      const result = editing ? await updateQuotation(workspaceId, initial.id, payload) : await createQuotation(workspaceId, payload)
      onSaved(result.id)
    } catch (failure) {
      setError(failure?.status === 0 ? 'Save could not be confirmed. Check the quotation register before retrying.' : quoteError(failure))
    } finally { submitting.current = false; setPending(false) }
  }
  return <section className="panel padded spaced">
    <div className="panel-heading"><h2>{editing ? 'Edit draft quotation' : 'Create draft quotation'}</h2></div>
    <form onSubmit={submit}>
      <fieldset disabled={pending} className="quote-fields">
        <label className="field">Reference<input required maxLength={40} value={fields.reference} onChange={(e) => field('reference', e.target.value)} /></label>
        <div className="quote-grid">
          <label className="field">Quotation date<input type="date" required value={fields.date} onChange={(e) => field('date', e.target.value)} /></label>
          <label className="field">Valid until (optional)<input type="date" min={fields.date} value={fields.valid_until} onChange={(e) => field('valid_until', e.target.value)} /></label>
          <label className="field">Currency<select className="plain-select" value={fields.currency} onChange={(e) => field('currency', e.target.value)}>{currencies.map((c) => <option key={c}>{c}</option>)}</select></label>
        </div>
        {editing ? <p className="muted">Supplier ID {fields.supplier_id} · BOM {fields.bom_id ?? 'not linked'}. These links cannot be changed on a draft.</p> : <>
          <RecordPicker kind="supplier" workspaceId={workspaceId} value={fields.supplier_id} onChange={(id) => field('supplier_id', id)} />
          <RecordPicker kind="bom" workspaceId={workspaceId} value={fields.bom_id} onChange={(id) => {
            setFields((old) => ({ ...old, bom_id: id, items: old.items.map((item) => ({ ...item, bom_item_id: null })) }))
          }} />
        </>}
        <h3 className="spaced">Line items</h3>
        {bomError && <p className="muted">{bomError}</p>}
        {bom && <div className="supplier-actions spaced">
          <select className="plain-select" aria-label="Select BOM item to link" value={linkId} onChange={(e) => setLinkId(e.target.value)}>
            <option value="">Select BOM item</option>{bom.items.filter((item) => !fields.items.some((line) => line.bom_item_id === item.id))
              .map((item) => <option key={item.id} value={item.id}>{item.name} · {item.quantity} {item.unit}</option>)}
          </select><button type="button" className="button secondary" disabled={!linkId || fields.items.length >= 500} onClick={addLinked}>Add linked item</button>
        </div>}
        {fields.items.map((item, index) => <div className="quote-line" key={index}>
          <strong>Line {index + 1}{item.bom_item_id ? ` · BOM item ${item.bom_item_id}` : ''}</strong>
          <div className="quote-grid">
            {[['description', 'Description', 200], ['quantity', 'Quantity', 16], ['unit', 'Unit', 30], ['price', `Unit price (${fields.currency})`, 16]].map(([key, title, max]) =>
              <label className="field" key={key}>{title}<input required maxLength={max} inputMode={key === 'price' || key === 'quantity' ? 'decimal' : 'text'}
                value={item[key]} onChange={(e) => line(index, key, e.target.value)} /></label>)}
          </div>
          <div className="supplier-actions">
            {item.bom_item_id && <button type="button" className="text-link" onClick={() => line(index, 'bom_item_id', null)}>Unlink BOM item</button>}
            <button type="button" className="text-link" disabled={fields.items.length === 1} onClick={() => field('items', fields.items.filter((_, i) => i !== index))}>Remove line</button>
          </div>
        </div>)}
        <button type="button" className="button secondary spaced" disabled={fields.items.length >= 500} onClick={() => field('items', [...fields.items, blankLine()])}><Plus size={16} /> Add line</button>
      </fieldset>
      {error && <p className="dashboard-error" role="alert">{error}</p>}
      <div className="supplier-actions spaced"><button className="button primary" disabled={pending} type="submit">{pending ? 'Saving…' : 'Save draft'}</button>
        <button className="button secondary" disabled={pending} type="button" onClick={onCancel}>Cancel</button></div>
    </form>
  </section>
}

function QuoteDetails({ workspaceId, id, canManage, onEdit, onChanged, onClose }) {
  const [part, setPart] = useState({ loading: true })
  const [supplier, setSupplier] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [next, setNext] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const submitting = useRef(false)
  useEffect(() => {
    const controller = new AbortController()
    setPart({ loading: true }); setSupplier('')
    getQuotation(workspaceId, id, controller.signal).then((data) => {
      if (controller.signal.aborted) return
      setPart({ data })
      getSupplier(workspaceId, data.supplier_id, controller.signal).then((record) => {
        if (!controller.signal.aborted) setSupplier(record.name)
      }).catch(() => { /* The supplier ID remains available if the name cannot be loaded. */ })
    }).catch((failure) => { if (!controller.signal.aborted) setPart({ error: quoteError(failure) }) })
    return () => controller.abort()
  }, [workspaceId, id, attempt])
  async function confirm() {
    if (!canManage || !next || submitting.current) return
    submitting.current = true; setPending(true); setError('')
    try {
      const data = await changeQuotationStatus(workspaceId, id, next)
      setPart({ data }); setNext(''); onChanged()
    } catch (failure) {
      setError(failure?.status === 0 ? 'Status change could not be confirmed. Refresh the quotation before retrying.' : quoteError(failure))
      setNext('')
      setAttempt((n) => n + 1); onChanged()
    } finally { submitting.current = false; setPending(false) }
  }
  const quote = part.data
  return <section className="panel padded spaced">
    <div className="panel-heading"><div><h2>{quote?.reference || 'Quotation details'}</h2><p>Stored quotation record</p></div>
      <button className="button secondary" disabled={pending} onClick={onClose}>Close details</button></div>
    {part.loading ? <div className="empty-state" role="status">Loading quotation…</div>
      : part.error ? <div className="dashboard-error" role="alert">{part.error}
        <button className="button secondary" onClick={() => setAttempt((n) => n + 1)}>Try again</button></div>
        : quote && <>
          <dl className="detail-list">{[
            ['Supplier', supplier ? `${supplier} (ID ${quote.supplier_id})` : `ID ${quote.supplier_id}`],
            ['BOM', quote.bom_id ? `ID ${quote.bom_id}` : 'Not linked'], ['Date', dateLabel(quote.date)],
            ['Valid until', dateLabel(quote.valid_until)], ['Status', label(quote.status)],
            ['Total', formatMoney(quote.total_minor, quote.currency)],
          ].map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl>
          <h3 className="spaced">Line items</h3>
          <div className="table-scroll"><table><thead><tr><th>Description</th><th>Quantity</th><th>Unit</th><th>Unit price</th><th>Line total</th></tr></thead>
            <tbody>{quote.items.map((item) => <tr key={item.id}><td>{item.description}</td><td>{item.quantity}</td><td>{item.unit}</td>
              <td>{formatMoney(item.unit_price_minor, quote.currency)}</td><td>{formatMoney(item.line_total_minor, quote.currency)}</td></tr>)}</tbody></table></div>
          {canManage && <div className="supplier-actions spaced">
            {quote.status === 'draft' && <button className="button secondary" disabled={pending} onClick={() => onEdit(quote)}>Edit draft</button>}
            {(transitions[quote.status] || []).map((status) => <button key={status} className="button secondary" disabled={pending}
              onClick={() => { setNext(status); setError('') }}>Mark {label(status)}</button>)}
          </div>}
          {next && <div className="guide-box spaced" role="alert"><p>Confirm changing this quotation to {label(next)}?</p>
            <div className="supplier-actions"><button className="button primary" disabled={pending} onClick={confirm}>{pending ? 'Saving…' : 'Confirm change'}</button>
              <button className="button secondary" disabled={pending} onClick={() => setNext('')}>Cancel</button></div></div>}
        </>}
    {error && <p className="dashboard-error" role="alert">{error}</p>}
  </section>
}

export function QuoteRegister({ part, query, status, onOpen, onPage, retry, selectionOpen }) {
  if (part.loading) return <div className="empty-state" role="status">Loading quotations…</div>
  if (part.error) return <div className="dashboard-error" role="alert">{part.error}<button className="button secondary" onClick={retry}>Try again</button></div>
  const page = part.data
  if (!page) return null
  const rows = page.items.filter((quote) => (!status || quote.status === status) &&
    `${quote.reference} ${quote.supplier_id}`.toLowerCase().includes(query.trim().toLowerCase()))
  return <>
    {rows.length ? <div className="table-scroll"><table><thead><tr><th>Reference</th><th>Supplier ID</th><th>Amount</th><th>Date</th><th>Status</th><th>Action</th></tr></thead>
      <tbody>{rows.map((quote) => <tr key={quote.id}><td className="table-strong">{quote.reference}</td><td>{quote.supplier_id}</td>
        <td>{formatMoney(quote.total_minor, quote.currency)}</td><td>{dateLabel(quote.date)}</td>
        <td><Badge tone={quote.status === 'accepted' ? 'low' : 'neutral'}>{label(quote.status)}</Badge></td>
        <td><button className="text-link" disabled={selectionOpen} onClick={() => onOpen(quote.id)}>Details <ChevronRight size={15} /></button></td></tr>)}</tbody></table></div>
      : <div className="empty-state">{page.total ? 'No quotations match on this page.' : 'No quotations in this workspace yet.'}</div>}
    <div className="supplier-pagination"><span>{page.total ? `${page.offset + 1}–${Math.min(page.offset + page.items.length, page.total)} of ${page.total}` : '0 quotations'}</span>
      <div className="supplier-actions"><button className="button secondary" disabled={!page.offset} onClick={() => onPage(Math.max(0, page.offset - SIZE))}><ChevronLeft size={15} /> Previous</button>
        <button className="button secondary" disabled={page.offset + page.limit >= page.total} onClick={() => onPage(page.offset + SIZE)}>Next <ChevronRight size={15} /></button></div></div>
  </>
}

export function QuotationsPage({ workspaceId, canManage }) {
  const [offset, setOffset] = useState(0)
  const [revision, setRevision] = useState(0)
  const [part, setPart] = useState({ loading: true })
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('')
  const [selection, setSelection] = useState(null)
  const [notice, setNotice] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    setPart({ loading: true })
    listQuotations(workspaceId, offset, SIZE, controller.signal).then((page) => {
      if (controller.signal.aborted) return
      if (page.offset && page.offset >= page.total) setOffset(Math.max(0, Math.ceil(page.total / SIZE - 1) * SIZE))
      else setPart({ data: page })
    }).catch((error) => { if (!controller.signal.aborted) setPart({ error: quoteError(error) }) })
    return () => controller.abort()
  }, [workspaceId, offset, revision])
  const refresh = () => setRevision((n) => n + 1)
  function saved(id) {
    setNotice('Draft quotation saved.'); setSelection({ mode: 'view', id }); setOffset(0); refresh()
  }
  function exportPage() {
    const rows = (part.data?.items || []).filter((quote) => (!status || quote.status === status) &&
      `${quote.reference} ${quote.supplier_id}`.toLowerCase().includes(query.trim().toLowerCase()))
    // Prevent user-entered references from being interpreted as spreadsheet formulas.
    const safeCell = (value) => /^[\s]*[=+@-]/.test(value) || /^[\t\r\n]/.test(value) ? `'${value}` : value
    downloadCsv('workspace-quotations.csv', rows.map((quote) => ({
      reference: safeCell(quote.reference), supplier_id: quote.supplier_id, date: quote.date,
      status: quote.status, currency: quote.currency, total_minor: Number.isSafeInteger(quote.total_minor) ? quote.total_minor : '',
    })))
  }
  return <>
    <PageHeader eyebrow="MANAGEMENT" title="Quotations" description="Review and manage stored workspace quotations.">
      <button className="button secondary" disabled={!part.data?.items.length} onClick={exportPage}>Export current page</button>
      {canManage && <button className="button primary" disabled={Boolean(selection)} onClick={() => { setNotice(''); setSelection({ mode: 'create' }) }}><Plus size={17} /> Create quotation</button>}
    </PageHeader>
    {notice && <p className="supplier-notice" role="status">{notice}</p>}
    <section className="panel"><div className="panel-heading"><div><h2>Quotation register</h2><p>Filter the current page by reference, supplier ID or status.</p></div></div>
      <div className="filter-bar"><label className="inline-search"><Search size={17} /><input aria-label="Search current page" placeholder="Search records" value={query} onChange={(e) => setQuery(e.target.value)} /></label>
        <select className="plain-select" aria-label="Filter current page by status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>{Object.keys(transitions).map((s) => <option key={s} value={s}>{label(s)}</option>)}</select></div>
      <QuoteRegister part={part} query={query} status={status} selectionOpen={Boolean(selection)} onOpen={(id) => { setNotice(''); setSelection({ mode: 'view', id }) }} onPage={setOffset} retry={refresh} />
    </section>
    {selection?.mode === 'view' && <QuoteDetails key={selection.id} workspaceId={workspaceId} id={selection.id} canManage={canManage}
      onEdit={(initial) => setSelection({ mode: 'edit', initial })} onChanged={refresh} onClose={() => setSelection(null)} />}
    {canManage && ['create', 'edit'].includes(selection?.mode) && <QuoteForm key={selection.initial?.id ?? 'new'} workspaceId={workspaceId}
      initial={selection.initial} onCancel={() => setSelection(null)} onSaved={saved} />}
    <div className="page-foot">Stored workspace records · Quotations are entered internally and are not externally verified.</div>
  </>
}
