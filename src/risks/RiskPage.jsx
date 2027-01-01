import React, { useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, Search } from 'lucide-react'
import { Badge, PageHeader } from '../components'
import { listSuppliers } from '../suppliers/api'
import { assessRisk, getRisk, listRisks, riskError, riskLevels } from './api'

const SIZE = 20
const label = (value) => String(value || '').replaceAll('_', ' ').replace(/\b\w/g, (c) => c.toUpperCase())
const stamp = (value) => {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? 'Unavailable' : date.toLocaleString()
}

function RiskBadge({ level }) {
  return <Badge tone={riskLevels.includes(level) && level !== 'unknown' ? level : 'neutral'}>{riskLevels.includes(level) ? label(level) : 'Unknown'}</Badge>
}

function SupplierPicker({ workspaceId, selected, onChange, allowAll }) {
  const [query, setQuery] = useState('')
  const [offset, setOffset] = useState(0)
  const [part, setPart] = useState({ loading: true })
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setPart({ loading: true })
    const timer = setTimeout(() => {
      listSuppliers(workspaceId, { q: query, offset, limit: SIZE }, controller.signal).then((page) => {
        if (!controller.signal.aborted) setPart({ page })
      }).catch((error) => { if (!controller.signal.aborted) setPart({ error: riskError(error) }) })
    }, 200)
    return () => { clearTimeout(timer); controller.abort() }
  }, [workspaceId, query, offset, attempt])
  const rows = part.page?.items || []
  return <div className="quote-picker">
    <label className="field">Find supplier<input value={query} maxLength={160} onChange={(e) => { setQuery(e.target.value); setOffset(0) }} /></label>
    <label className="field">Supplier<select className="plain-select" value={selected?.id || ''} onChange={(e) => {
      if (!e.target.value) onChange(null)
      else onChange(rows.find((s) => s.id === Number(e.target.value)) || selected)
    }}>
      <option value="">{allowAll ? 'All suppliers' : 'Select supplier'}</option>
      {selected && !rows.some((s) => s.id === selected.id) && <option value={selected.id}>{selected.name}</option>}
      {rows.map((s) => <option key={s.id} value={s.id}>{s.name} · ID {s.id}</option>)}
    </select></label>
    {part.loading && <p role="status">Loading suppliers…</p>}
    {part.error && <p role="alert">{part.error} <button className="text-link" onClick={() => setAttempt((n) => n + 1)}>Try again</button></p>}
    {part.page && <div className="supplier-actions spaced">
      <button className="button secondary" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - SIZE))}>Previous</button>
      <button className="button secondary" disabled={offset + part.page.limit >= part.page.total} onClick={() => setOffset(offset + SIZE)}>Next</button>
      {!rows.length && <span className="muted">No matching suppliers.</span>}
    </div>}
  </div>
}

function Criteria() {
  return <section className="panel padded spaced"><h2>Rule criteria</h2>
    <p className="muted">Current rules_v1 use stored records. Overall risk is the highest known severity. Unknown rules do not raise the overall level.</p>
    <dl className="detail-list">{[
      ['Lead time', 'Up to 14 days: Low. 15–30: Medium. Over 30: High. Missing: Unknown.'],
      ['Performance', '90 or above: Low. 75–89: Medium. Below 75: High. Missing: Unknown.'],
      ['Supplier status', 'Inactive: High. Active alone: Unknown.'],
      ['Completeness', 'Missing name, category, lead time or score: Unknown. Complete information: Low.'],
      ['Order cancellations', 'Fewer than 3 history records: Unknown. At least 50% cancelled: High. At least 25%: Medium. Otherwise: Low. History includes ordered, partially received, received and cancelled orders.'],
      ['Quotation validity', 'Any expired received or under-review quotation: Medium. No open quotations or missing validity dates: Unknown unless an expired quotation exists. Otherwise: Low.'],
    ].map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl>
    <p className="muted">These are application rules for stored demo information. They are not independently validated standards or predictions.</p>
  </section>
}

function RiskDetails({ workspaceId, id, close }) {
  const [part, setPart] = useState({ loading: true })
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setPart({ loading: true })
    getRisk(workspaceId, id, controller.signal).then((data) => {
      if (!controller.signal.aborted) setPart({ data })
    }).catch((error) => { if (!controller.signal.aborted) setPart({ error: riskError(error) }) })
    return () => controller.abort()
  }, [workspaceId, id, attempt])
  const risk = part.data
  return <section className="panel padded spaced"><div className="panel-heading"><h2>Assessment details</h2>
    <button className="button secondary" onClick={close}>Close details</button></div>
    {part.loading ? <p role="status">Loading assessment…</p> : part.error ? <div className="dashboard-error" role="alert">{part.error}
      <button className="button secondary" onClick={() => setAttempt((n) => n + 1)}>Try again</button></div> : risk && <>
      <dl className="detail-list">{[
        ['Supplier', `${risk.supplier_name} (ID ${risk.supplier_id})`], ['Assessed', stamp(risk.assessed_at)],
        ['Overall risk', <RiskBadge level={risk.level} />], ['Reason', risk.reason],
        ['Rule version', risk.details?.version || risk.rule_code || 'Unavailable'],
      ].map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl>
      <h3 className="spaced">Rule results</h3>
      {risk.details?.rules?.length ? <div className="risk-rule-list">{risk.details.rules.map((rule) => <article className="quote-line" key={rule.code}>
        <div className="supplier-actions"><strong>{label(rule.code)}</strong><RiskBadge level={rule.level} /></div>
        <p className="muted">{rule.explanation}</p>
        <dl className="detail-list">{Object.entries(rule.evidence || {}).map(([key, value]) => <div key={key}>
          <dt>{label(key)}</dt><dd>{value === null || value === '' ? 'Not provided' : String(value)}</dd></div>)}</dl>
      </article>)}</div> : <p className="muted">Detailed rule evidence was not stored for this assessment.</p>}
    </>}
  </section>
}

export function RiskRegister({ part, onOpen, onPage, retry }) {
  if (part.loading) return <div className="empty-state" role="status">Loading risk assessments…</div>
  if (part.error) return <div className="dashboard-error" role="alert">{part.error}<button className="button secondary" onClick={retry}>Try again</button></div>
  const page = part.data
  if (!page) return null
  return <>
    {page.items.length ? <div className="table-scroll"><table><thead><tr><th>Supplier</th><th>Risk</th><th>Reason</th><th>Assessed</th><th>Action</th></tr></thead>
      <tbody>{page.items.map((risk) => <tr key={risk.id}><td className="table-strong">{risk.supplier_name}<small className="supplier-id">ID {risk.supplier_id}</small></td>
        <td><RiskBadge level={risk.level} /></td><td className="risk-reason">{risk.reason}</td><td>{stamp(risk.assessed_at)}</td>
        <td><button className="text-link" onClick={() => onOpen(risk.id)}>Details <ChevronRight size={15} /></button></td></tr>)}</tbody></table></div>
      : <div className="empty-state">No assessments match this workspace or filter.</div>}
    <div className="supplier-pagination"><span>{page.total ? `${page.offset + 1}–${Math.min(page.offset + page.items.length, page.total)} of ${page.total}` : '0 assessments'}</span>
      <div className="supplier-actions"><button className="button secondary" disabled={!page.offset} onClick={() => onPage(Math.max(0, page.offset - SIZE))}><ChevronLeft size={15} /> Previous</button>
        <button className="button secondary" disabled={page.offset + page.limit >= page.total} onClick={() => onPage(page.offset + SIZE)}>Next <ChevronRight size={15} /></button></div></div>
  </>
}

export function RiskPage({ workspaceId, canAssess }) {
  const [supplier, setSupplier] = useState(null)
  const [level, setLevel] = useState('')
  const [offset, setOffset] = useState(0)
  const [revision, setRevision] = useState(0)
  const [part, setPart] = useState({ loading: true })
  const [selected, setSelected] = useState(null)
  const [showAssess, setShowAssess] = useState(false)
  const [target, setTarget] = useState(null)
  const [confirming, setConfirming] = useState(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const submitting = useRef(false)
  useEffect(() => {
    const controller = new AbortController()
    setPart({ loading: true })
    listRisks(workspaceId, { supplierId: supplier?.id, level, offset, limit: SIZE }, controller.signal).then((page) => {
      if (controller.signal.aborted) return
      if (page.offset && page.offset >= page.total) setOffset(Math.max(0, Math.ceil(page.total / SIZE - 1) * SIZE))
      else setPart({ data: page })
    }).catch((failure) => { if (!controller.signal.aborted) setPart({ error: riskError(failure) }) })
    return () => controller.abort()
  }, [workspaceId, supplier?.id, level, offset, revision])
  async function run() {
    if (!canAssess || !target || submitting.current) return
    submitting.current = true; setPending(true); setError(''); setNotice('')
    try {
      const result = await assessRisk(workspaceId, target.id)
      setSelected(result.id); setShowAssess(false); setTarget(null); setConfirming(false)
      setSupplier(null); setLevel(''); setOffset(0); setRevision((n) => n + 1)
      setNotice('Risk assessment saved.')
    } catch (failure) {
      setError(failure?.status === 0 ? 'Assessment could not be confirmed. Check the register before retrying.' : riskError(failure))
      setConfirming(false); setRevision((n) => n + 1)
    } finally { submitting.current = false; setPending(false) }
  }
  return <>
    <PageHeader eyebrow="INTELLIGENCE" title="Risk detection" description="Review stored, rule-based supplier assessments.">
      {canAssess && <button className="button primary" disabled={showAssess} onClick={() => { setShowAssess(true); setError(''); setNotice('') }}>Run assessment</button>}
    </PageHeader>
    {notice && <p className="supplier-notice" role="status">{notice}</p>}
    {showAssess && canAssess && <section className="panel padded spaced"><h2>Assess a supplier</h2>
      <fieldset className="quote-fields" disabled={pending || confirming}>
        <SupplierPicker workspaceId={workspaceId} selected={target} onChange={setTarget} />
      </fieldset>
      {error && <p className="dashboard-error" role="alert">{error}</p>}
      {confirming ? <div className="guide-box spaced"><p>Run the current rules for {target?.name} and save a new assessment?</p>
        <div className="supplier-actions"><button className="button primary" disabled={pending} onClick={run}>{pending ? 'Assessing…' : 'Confirm assessment'}</button>
          <button className="button secondary" disabled={pending} onClick={() => setConfirming(false)}>Back</button></div></div>
        : <div className="supplier-actions spaced"><button className="button primary" disabled={!target || pending} onClick={() => setConfirming(true)}>Review assessment</button>
          <button className="button secondary" disabled={pending} onClick={() => { setShowAssess(false); setTarget(null); setError('') }}>Cancel</button></div>}
    </section>}
    <section className="panel spaced"><div className="panel-heading"><div><h2>Risk assessment register</h2><p>Filter stored assessments by supplier or level.</p></div></div>
      <div className="filter-bar"><label className="inline-search"><Search size={16} /><select aria-label="Risk level" value={level}
        onChange={(e) => { setLevel(e.target.value); setOffset(0); setSelected(null) }}><option value="">All levels</option>
        {riskLevels.map((v) => <option key={v} value={v}>{label(v)}</option>)}</select></label></div>
      <div className="risk-filter-picker"><SupplierPicker workspaceId={workspaceId} selected={supplier} allowAll onChange={(value) => {
        setSupplier(value); setOffset(0); setSelected(null)
      }} /></div>
      <RiskRegister part={part} onOpen={setSelected} onPage={(value) => { setOffset(value); setSelected(null) }} retry={() => setRevision((n) => n + 1)} />
    </section>
    {selected && <RiskDetails key={selected} workspaceId={workspaceId} id={selected} close={() => setSelected(null)} />}
    <Criteria />
  </>
}
