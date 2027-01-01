import React, { useEffect, useState } from 'react'
import { ChevronLeft, ChevronRight, Search } from 'lucide-react'
import { Badge, PageHeader } from '../components'
import { formatMoney, listQuotations } from '../quotations/api'
import { comparisonError, comparisonRisks, comparisonSorts, getComparison, listComparisons, priceExplanation } from './comparison'

const SIZE = 20
const label = (value) => String(value || '').replaceAll('_', ' ').replace(/\b\w/g, (c) => c.toUpperCase())
const riskLabel = (risk) => risk == null ? 'No assessment' : label(risk)
const scoreLabel = (score) => score == null ? 'Unavailable' : `${score} / 100`
const sortLabels = { score: 'Score (highest first)', price: 'Comparable price (lowest first)', lead_time: 'Lead time (shortest first)', performance: 'Performance (highest first)', name: 'Name' }

function ReferencePicker({ workspaceId, selected, onChange }) {
  const [offset, setOffset] = useState(0)
  const [part, setPart] = useState({ loading: true })
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setPart({ loading: true })
    listQuotations(workspaceId, offset, SIZE, controller.signal).then((page) => {
      if (!controller.signal.aborted) setPart({ page })
    }).catch((error) => { if (!controller.signal.aborted) setPart({ error: comparisonError(error) }) })
    return () => controller.abort()
  }, [workspaceId, offset, attempt])
  const quotes = part.page?.items.filter((q) => ['received', 'under_review', 'accepted'].includes(q.status)) || []
  return <div className="quote-picker">
    <label className="field">Reference quotation for price comparison
      <select className="plain-select" value={selected?.id || ''} onChange={(e) => {
        if (!e.target.value) onChange(null)
        else onChange(quotes.find((q) => q.id === Number(e.target.value)) || selected)
      }}>
        <option value="">Select a reference quotation</option>
        {selected && !quotes.some((q) => q.id === selected.id) && <option value={selected.id}>{selected.reference} · {selected.currency}</option>}
        {quotes.map((q) => <option key={q.id} value={q.id}>{q.reference} · {q.currency}</option>)}
      </select></label>
    <p className="muted">Prices require matching items, quantities, units and currency. Without a reference, price scores are unavailable.</p>
    {part.loading && <p role="status">Loading reference quotations…</p>}
    {part.error && <p role="alert">{part.error} <button className="text-link" onClick={() => setAttempt((n) => n + 1)}>Try again</button></p>}
    {part.page && <div className="supplier-actions spaced">
      <button className="button secondary" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - SIZE))}><ChevronLeft size={15} /> Previous</button>
      <button className="button secondary" disabled={offset + part.page.limit >= part.page.total} onClick={() => setOffset(offset + SIZE)}>Next <ChevronRight size={15} /></button>
      {!quotes.length && <span className="muted">No eligible references on this page.</span>}
    </div>}
  </div>
}

function MethodPanel({ method }) {
  return <section className="panel padded spaced">
    <h2>Comparison method</h2>
    <div className="supplier-actions spaced">{Object.entries(method.weights).map(([key, weight]) =>
      <Badge key={key}>{label(key)} · {weight}%</Badge>)}</div>
    <p className="muted spaced">{method.explanation}</p>
    <p className="muted spaced">Coverage is the percentage of scoring weights with available data. Scores with different coverage may be less comparable.</p>
  </section>
}

function Spend({ values }) {
  const entries = Object.entries(values || {})
  return entries.length ? <ul>{entries.map(([currency, amount]) => <li key={currency}>{formatMoney(amount, currency)}</li>)}</ul> : <span>Unavailable</span>
}

function ComparisonDetail({ workspaceId, id, quotationId, close }) {
  const [part, setPart] = useState({ loading: true })
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setPart({ loading: true })
    getComparison(workspaceId, id, quotationId, controller.signal).then((data) => {
      if (!controller.signal.aborted) setPart({ data })
    }).catch((error) => { if (!controller.signal.aborted) setPart({ error: comparisonError(error) }) })
    return () => controller.abort()
  }, [workspaceId, id, quotationId, attempt])
  const supplier = part.data?.supplier
  return <section className="panel padded spaced">
    <div className="panel-heading"><h2>{supplier?.name || 'Supplier comparison details'}</h2>
      <button className="button secondary" onClick={close}>Close details</button></div>
    {part.loading ? <p role="status">Loading comparison…</p> : part.error ? <div className="dashboard-error" role="alert">{part.error}
      <button className="button secondary" onClick={() => setAttempt((n) => n + 1)}>Try again</button></div> : supplier && <>
      <dl className="detail-list">{[
        ['Category', supplier.category], ['Status', label(supplier.status)],
        ['Comparable quotation', supplier.price ? `${supplier.price.reference} · ${formatMoney(supplier.price.total_minor, supplier.price.currency)}` : priceExplanation(supplier.price_unavailable_reason)],
        ['Lead time', supplier.lead_days == null ? 'Unavailable' : `${supplier.lead_days} days`],
        ['Performance', supplier.performance_score == null ? 'Unavailable' : `${supplier.performance_score}%`],
        ['Risk', riskLabel(supplier.risk_level)], ['Risk explanation', supplier.risk_reason || 'Unavailable'],
        ['Overall score', scoreLabel(supplier.overall_score)], ['Coverage', `${supplier.coverage_percent}%`],
      ].map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}
        <div><dt>Historical spending by currency</dt><dd><Spend values={supplier.historical_spend_minor} /></dd></div></dl>
      <h3 className="spaced">Score components</h3>
      <div className="table-scroll"><table><thead><tr><th>Criterion</th><th>Weight</th><th>Score</th></tr></thead>
        <tbody>{Object.entries(supplier.components || {}).map(([key, component]) => <tr key={key}>
          <td>{label(key)}</td><td>{component.weight}%</td><td>{scoreLabel(component.score)}</td></tr>)}</tbody></table></div>
    </>}
  </section>
}

export function ComparisonRegister({ part, sort, onOpen, onPage, retry }) {
  if (part.loading) return <div className="empty-state" role="status">Loading supplier comparisons…</div>
  if (part.error) return <div className="dashboard-error" role="alert">{part.error}<button className="button secondary" onClick={retry}>Try again</button></div>
  const page = part.data
  if (!page) return null
  return <>
    {page.items.length ? <div className="table-scroll"><table><thead><tr>
      {sort === 'score' && <th>Position</th>}<th>Supplier</th><th>Comparable price</th><th>Lead time</th><th>Performance</th><th>Risk</th><th>Score</th><th>Coverage</th><th>Action</th>
    </tr></thead><tbody>{page.items.map((row, index) => <tr key={row.supplier_id}>
      {sort === 'score' && <td>{row.overall_score == null ? '—' : page.offset + index + 1}</td>}
      <td className="table-strong">{row.name}<small className="supplier-id">{row.category}</small></td>
      <td>{row.price ? formatMoney(row.price.total_minor, row.price.currency) : <><span>Unavailable</span>
        <small className="supplier-id">{priceExplanation(row.price_unavailable_reason)}</small></>}</td>
      <td>{row.lead_days == null ? 'Unavailable' : `${row.lead_days} days`}</td>
      <td>{row.performance_score == null ? 'Unavailable' : `${row.performance_score}%`}</td>
      <td><Badge tone={['low', 'medium', 'high'].includes(row.risk_level) ? row.risk_level : 'neutral'}>{riskLabel(row.risk_level)}</Badge></td>
      <td className="table-strong">{scoreLabel(row.overall_score)}</td><td>{row.coverage_percent}%</td>
      <td><button className="text-link" onClick={() => onOpen(row.supplier_id)}>Details <ChevronRight size={15} /></button></td>
    </tr>)}</tbody></table></div> : <div className="empty-state">No suppliers match these filters.</div>}
    <div className="supplier-pagination"><span>{page.total ? `${page.offset + 1}–${Math.min(page.offset + page.items.length, page.total)} of ${page.total}` : '0 suppliers'}</span>
      <div className="supplier-actions"><button className="button secondary" disabled={!page.offset} onClick={() => onPage(Math.max(0, page.offset - SIZE))}><ChevronLeft size={15} /> Previous</button>
        <button className="button secondary" disabled={page.offset + page.limit >= page.total} onClick={() => onPage(page.offset + SIZE)}>Next <ChevronRight size={15} /></button></div></div>
  </>
}

export function SupplierComparisonPage({ workspaceId }) {
  const [reference, setReference] = useState(null)
  const [filters, setFilters] = useState({ q: '', category: '', status: '', risk: '', sort: 'score', offset: 0 })
  const [part, setPart] = useState({ loading: true })
  const [revision, setRevision] = useState(0)
  const [selected, setSelected] = useState(null)
  const quotationId = reference?.id
  function change(key, value) { setFilters((old) => ({ ...old, [key]: value, offset: 0 })); setSelected(null) }
  useEffect(() => {
    const controller = new AbortController()
    setPart({ loading: true })
    const timer = setTimeout(() => {
      listComparisons(workspaceId, { ...filters, quotationId, limit: SIZE }, controller.signal).then((page) => {
        if (controller.signal.aborted) return
        if (page.offset && page.offset >= page.total) setFilters((old) => ({ ...old, offset: Math.max(0, Math.ceil(page.total / SIZE - 1) * SIZE) }))
        else setPart({ data: page })
      }).catch((error) => { if (!controller.signal.aborted) setPart({ error: comparisonError(error) }) })
    }, 200)
    return () => { clearTimeout(timer); controller.abort() }
  }, [workspaceId, filters, quotationId, revision])
  return <>
    <PageHeader eyebrow="WORKSPACE" title="Supplier comparison" description="Compare stored supplier records using the workspace scoring rules." />
    <ReferencePicker workspaceId={workspaceId} selected={reference} onChange={(value) => {
      setReference(value); setSelected(null); setFilters((old) => ({ ...old, offset: 0 }))
    }} />
    {part.data && <MethodPanel method={part.data.method} />}
    <section className="panel spaced"><div className="panel-heading"><div><h2>Supplier comparisons</h2>
      <p>Positions follow the selected score sort within the filtered results.</p></div></div>
      <div className="filter-bar">
        <label className="inline-search"><Search size={17} /><input aria-label="Search suppliers" placeholder="Search suppliers" maxLength={160} value={filters.q} onChange={(e) => change('q', e.target.value)} /></label>
        <input className="plain-select" aria-label="Exact category" placeholder="Exact category" maxLength={120} value={filters.category} onChange={(e) => change('category', e.target.value)} />
        {[['status', ['active', 'inactive']], ['risk', comparisonRisks]].map(([key, options]) =>
          <select key={key} className="plain-select" aria-label={`Filter by ${key}`} value={filters[key]} onChange={(e) => change(key, e.target.value)}>
            <option value="">All {key}</option>{options.map((v) => <option key={v} value={v}>{label(v)}</option>)}</select>)}
        <select className="plain-select" aria-label="Sort comparisons" value={filters.sort} onChange={(e) => change('sort', e.target.value)}>
          {comparisonSorts.map((sort) => <option key={sort} value={sort}>{sortLabels[sort]}</option>)}</select>
      </div>
      <ComparisonRegister part={part} sort={filters.sort} onOpen={setSelected}
        onPage={(offset) => { setFilters((old) => ({ ...old, offset })); setSelected(null) }} retry={() => setRevision((n) => n + 1)} />
    </section>
    {selected && <ComparisonDetail key={`${selected}-${quotationId || 'none'}`} workspaceId={workspaceId} id={selected}
      quotationId={quotationId} close={() => setSelected(null)} />}
    <div className="page-foot">Stored demo records · Supplier performance and risk are not independently verified.</div>
  </>
}
