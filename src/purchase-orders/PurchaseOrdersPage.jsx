import React, { useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, Plus, Search } from 'lucide-react'
import { Badge, PageHeader } from '../components'
import { downloadCsv } from '../data'
import { getSupplier } from '../suppliers/api'
import { formatMoney, getQuotation } from '../quotations/api'
import { availableStatuses, changeOrderStatus, createOrder, eligibleQuotations, getOrder, listOrders,
  nextStatuses, orderError, updateOrderDate } from './api'

const SIZE = 20
const label = (value) => String(value || '').replaceAll('_', ' ').replace(/\b\w/g, (c) => c.toUpperCase())
const dateLabel = (value) => value ? new Date(`${value}T12:00:00`).toLocaleDateString() : '—'

function OrderLines({ order }) {
  return <div className="table-scroll"><table><thead><tr><th>Description</th><th>Quantity</th><th>Unit</th><th>Agreed unit price</th><th>Line total</th></tr></thead>
    <tbody>{order.items.map((item) => <tr key={item.id}><td>{item.description}</td><td>{item.quantity}</td><td>{item.unit}</td>
      <td>{formatMoney(item.unit_price_minor, order.currency)}</td><td>{formatMoney(item.line_total_minor, order.currency)}</td></tr>)}</tbody></table></div>
}

function CreateOrder({ workspaceId, close, saved }) {
  const [choices, setChoices] = useState({ loading: true })
  const [attempt, setAttempt] = useState(0)
  const [query, setQuery] = useState('')
  const [id, setId] = useState('')
  const [date, setDate] = useState('')
  const [quote, setQuote] = useState({ data: null })
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const submitting = useRef(false)
  useEffect(() => {
    const controller = new AbortController()
    setChoices({ loading: true })
    eligibleQuotations(workspaceId, controller.signal).then((data) => {
      if (!controller.signal.aborted) setChoices({ data })
    }).catch((failure) => { if (!controller.signal.aborted) setChoices({ error: orderError(failure) }) })
    return () => controller.abort()
  }, [workspaceId, attempt])
  useEffect(() => {
    if (!id) { setQuote({ data: null }); return }
    const controller = new AbortController()
    setQuote({ loading: true })
    getQuotation(workspaceId, Number(id), controller.signal).then((data) => {
      if (!controller.signal.aborted) setQuote({ data })
    }).catch((failure) => { if (!controller.signal.aborted) setQuote({ error: orderError(failure) }) })
    return () => controller.abort()
  }, [workspaceId, id])
  async function submit(e) {
    e.preventDefault()
    if (submitting.current || !quote.data || quote.data.id !== Number(id) || quote.data.status !== 'accepted') return
    submitting.current = true; setPending(true); setError('')
    try {
      const order = await createOrder(workspaceId, Number(id), date)
      saved(order.id)
    } catch (failure) {
      setError(failure?.status === 0 ? 'Creation could not be confirmed. Check the order register before retrying.' : orderError(failure))
      setAttempt((n) => n + 1); setId('')
    } finally { submitting.current = false; setPending(false) }
  }
  const filtered = choices.data?.filter((item) => `${item.reference} ${item.supplier_id}`.toLowerCase().includes(query.trim().toLowerCase()))
  return <section className="panel padded spaced"><div className="panel-heading"><h2>Create internal purchase order</h2></div>
    <p className="muted">Select an accepted quotation. Its supplier, currency, quantities and prices are copied by the server.</p>
    <form onSubmit={submit}><fieldset disabled={pending} className="quote-fields">
      <label className="field">Search eligible quotations<input value={query} onChange={(e) => setQuery(e.target.value)} /></label>
      {choices.loading && <p role="status">Loading eligible quotations…</p>}
      {choices.error && <p className="dashboard-error" role="alert">{choices.error} <button type="button" className="button secondary" onClick={() => setAttempt((n) => n + 1)}>Try again</button></p>}
      {choices.data && !choices.data.length && <p className="muted">No accepted quotations without an existing order are available.</p>}
      {choices.data && choices.data.length > 0 && <label className="field">Accepted quotation
        <select className="plain-select" required value={id} onChange={(e) => setId(e.target.value)}>
          <option value="">Select quotation</option>{id && !filtered?.some((item) => item.id === Number(id)) && <option value={id}>Selected ID {id}</option>}
          {filtered?.map((item) => <option key={item.id} value={item.id}>{item.reference} · Supplier ID {item.supplier_id}</option>)}
        </select></label>}
      <label className="field">Order date (optional)<input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></label>
      {quote.loading && <p role="status">Loading agreed quotation…</p>}
      {quote.error && <p role="alert" className="dashboard-error">{quote.error}</p>}
      {quote.data && <><h3>Agreed quotation lines</h3><p className="muted">Supplier ID {quote.data.supplier_id} · {formatMoney(quote.data.total_minor, quote.data.currency)}</p>
        <OrderLines order={quote.data} /></>}
    </fieldset>
      {error && <p className="dashboard-error" role="alert">{error}</p>}
      <div className="supplier-actions spaced"><button className="button primary" type="submit" disabled={pending || !quote.data || quote.data.id !== Number(id) || quote.data.status !== 'accepted'}>
        {pending ? 'Creating…' : 'Create internal order'}</button>
        <button className="button secondary" type="button" disabled={pending} onClick={close}>Cancel</button></div>
    </form>
  </section>
}

function OrderDetails({ workspaceId, id, canManage, canApprove, close, changed }) {
  const [part, setPart] = useState({ loading: true })
  const [related, setRelated] = useState({})
  const [attempt, setAttempt] = useState(0)
  const [action, setAction] = useState('')
  const [date, setDate] = useState('')
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const submitting = useRef(false)
  useEffect(() => {
    const controller = new AbortController()
    setPart({ loading: true }); setRelated({})
    getOrder(workspaceId, id, controller.signal).then((order) => {
      if (controller.signal.aborted) return
      setPart({ data: order }); setDate(order.date)
      getSupplier(workspaceId, order.supplier_id, controller.signal).then((s) => {
        if (!controller.signal.aborted) setRelated((old) => ({ ...old, supplier: s.name }))
      }).catch(() => {})
      getQuotation(workspaceId, order.quotation_id, controller.signal).then((q) => {
        if (!controller.signal.aborted) setRelated((old) => ({ ...old, quotation: q.reference }))
      }).catch(() => {})
    }).catch((failure) => { if (!controller.signal.aborted) setPart({ error: orderError(failure) }) })
    return () => controller.abort()
  }, [workspaceId, id, attempt])
  async function confirm(e) {
    e.preventDefault()
    if (!canManage || !action || submitting.current) return
    submitting.current = true; setPending(true); setError('')
    try {
      const order = action === 'date' ? await updateOrderDate(workspaceId, id, date) : await changeOrderStatus(workspaceId, id, action)
      setPart({ data: order }); setAction(''); changed()
    } catch (failure) {
      setError(failure?.status === 0 ? 'The change could not be confirmed. Check the refreshed order before retrying.' : orderError(failure))
      setAction(''); setAttempt((n) => n + 1); changed()
    } finally { submitting.current = false; setPending(false) }
  }
  const order = part.data
  return <section className="panel padded spaced"><div className="panel-heading"><div><h2>{order?.reference || 'Purchase order details'}</h2>
    <p>Internal demo record</p></div><button className="button secondary" disabled={pending} onClick={close}>Close details</button></div>
    {part.loading ? <p role="status">Loading order…</p> : part.error ? <p className="dashboard-error" role="alert">{part.error}
      <button className="button secondary" onClick={() => setAttempt((n) => n + 1)}>Try again</button></p> : order && <>
      <dl className="detail-list">{[
        ['Supplier', related.supplier ? `${related.supplier} (ID ${order.supplier_id})` : `ID ${order.supplier_id}`],
        ['Quotation', related.quotation ? `${related.quotation} (ID ${order.quotation_id})` : `ID ${order.quotation_id}`],
        ['Date', dateLabel(order.date)], ['Status', label(order.status)], ['Currency', order.currency],
        ['Total', formatMoney(order.total_minor, order.currency)], ['Approved by', order.approved_by ? `User ID ${order.approved_by}` : '—'],
      ].map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl>
      <h3 className="spaced">Agreed order lines</h3><OrderLines order={order} />
      {canManage && <div className="supplier-actions spaced">
        {order.status === 'draft' && <button className="button secondary" disabled={pending} onClick={() => setAction('date')}>Edit date</button>}
        {availableStatuses(order.status, canApprove).map((status) => <button key={status} className="button secondary" disabled={pending} onClick={() => { setAction(status); setError('') }}>Mark {label(status)}</button>)}
      </div>}
      {action && <form className="guide-box spaced" onSubmit={confirm}>
        {action === 'date' ? <label className="field">Order date<input type="date" required value={date} onChange={(e) => setDate(e.target.value)} /></label>
          : <p>Confirm changing the internal order to {label(action)}?</p>}
        <div className="supplier-actions"><button className="button primary" disabled={pending} type="submit">{pending ? 'Saving…' : 'Confirm change'}</button>
          <button className="button secondary" disabled={pending} type="button" onClick={() => { setAction(''); setDate(order.date) }}>Cancel</button></div>
      </form>}
    </>}
    {error && <p className="dashboard-error" role="alert">{error}</p>}
  </section>
}

export function OrderRegister({ part, query, status, onOpen, onPage, retry, selectionOpen }) {
  if (part.loading) return <div className="empty-state" role="status">Loading purchase orders…</div>
  if (part.error) return <div className="dashboard-error" role="alert">{part.error}<button className="button secondary" onClick={retry}>Try again</button></div>
  const page = part.data
  if (!page) return null
  const rows = page.items.filter((order) => (!status || order.status === status) &&
    `${order.reference} ${order.supplier_id} ${order.quotation_id}`.toLowerCase().includes(query.trim().toLowerCase()))
  return <>
    {rows.length ? <div className="table-scroll"><table><thead><tr><th>Reference</th><th>Supplier ID</th><th>Quotation ID</th><th>Value</th><th>Date</th><th>Status</th><th>Action</th></tr></thead>
      <tbody>{rows.map((order) => <tr key={order.id}><td className="table-strong">{order.reference}</td><td>{order.supplier_id}</td><td>{order.quotation_id}</td>
        <td>{formatMoney(order.total_minor, order.currency)}</td><td>{dateLabel(order.date)}</td><td><Badge tone={order.status === 'received' ? 'low' : 'neutral'}>{label(order.status)}</Badge></td>
        <td><button className="text-link" disabled={selectionOpen} onClick={() => onOpen(order.id)}>Details <ChevronRight size={15} /></button></td></tr>)}</tbody>
    </table></div> : <div className="empty-state">{page.total ? 'No orders match on this page.' : 'No purchase orders in this workspace yet.'}</div>}
    <div className="supplier-pagination"><span>{page.total ? `${page.offset + 1}–${Math.min(page.offset + page.items.length, page.total)} of ${page.total}` : '0 orders'}</span>
      <div className="supplier-actions"><button className="button secondary" disabled={!page.offset} onClick={() => onPage(Math.max(0, page.offset - SIZE))}><ChevronLeft size={15} /> Previous</button>
        <button className="button secondary" disabled={page.offset + page.limit >= page.total} onClick={() => onPage(page.offset + SIZE)}>Next <ChevronRight size={15} /></button></div></div>
  </>
}

export function PurchaseOrdersPage({ workspaceId, canManage, canApprove }) {
  const [offset, setOffset] = useState(0)
  const [revision, setRevision] = useState(0)
  const [part, setPart] = useState({ loading: true })
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('')
  const [selection, setSelection] = useState(null)
  const [notice, setNotice] = useState('')
  const refresh = () => setRevision((n) => n + 1)
  useEffect(() => {
    const controller = new AbortController()
    setPart({ loading: true })
    listOrders(workspaceId, offset, SIZE, controller.signal).then((page) => {
      if (controller.signal.aborted) return
      if (page.offset && page.offset >= page.total) setOffset(Math.max(0, Math.ceil(page.total / SIZE - 1) * SIZE))
      else setPart({ data: page })
    }).catch((failure) => { if (!controller.signal.aborted) setPart({ error: orderError(failure) }) })
    return () => controller.abort()
  }, [workspaceId, offset, revision])
  function saved(id) { setNotice('Internal purchase order created.'); setSelection({ id }); setOffset(0); refresh() }
  function exportPage() {
    const safe = (value) => /^\s*[=+@-]/.test(value) ? `'${value}` : value
    const rows = (part.data?.items || []).filter((o) => (!status || o.status === status) &&
      `${o.reference} ${o.supplier_id} ${o.quotation_id}`.toLowerCase().includes(query.trim().toLowerCase()))
    downloadCsv('workspace-purchase-orders.csv', rows.map((o) => ({ reference: safe(o.reference), supplier_id: o.supplier_id,
      quotation_id: o.quotation_id, date: o.date, status: o.status, currency: o.currency,
      total_minor: Number.isSafeInteger(o.total_minor) ? o.total_minor : '' })))
  }
  return <>
    <PageHeader eyebrow="MANAGEMENT" title="Purchase orders" description="Track internal purchase order records.">
      <button className="button secondary" disabled={!part.data?.items.length} onClick={exportPage}>Export current page</button>
      {canManage && <button className="button primary" disabled={Boolean(selection)} onClick={() => { setNotice(''); setSelection({ create: true }) }}><Plus size={17} /> Create order</button>}
    </PageHeader>
    {notice && <p className="supplier-notice" role="status">{notice}</p>}
    <section className="panel"><div className="panel-heading"><div><h2>Order register</h2><p>Filter the current page by reference, supplier ID, quotation ID or status.</p></div></div>
      <div className="filter-bar"><label className="inline-search"><Search size={17} /><input aria-label="Search current page" placeholder="Search records" value={query} onChange={(e) => setQuery(e.target.value)} /></label>
        <select className="plain-select" aria-label="Filter current page by status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>{Object.keys(nextStatuses).map((s) => <option key={s} value={s}>{label(s)}</option>)}</select></div>
      <OrderRegister part={part} query={query} status={status} selectionOpen={Boolean(selection)} onOpen={(id) => setSelection({ id })} onPage={setOffset} retry={refresh} />
    </section>
    {selection?.create && canManage && <CreateOrder workspaceId={workspaceId} close={() => setSelection(null)} saved={saved} />}
    {selection?.id && <OrderDetails key={selection.id} workspaceId={workspaceId} id={selection.id} canManage={canManage} canApprove={canApprove}
      close={() => setSelection(null)} changed={refresh} />}
    <div className="page-foot">Internal demo records only · Status changes do not send orders to suppliers.</div>
  </>
}
