import React, { useEffect, useState } from 'react'
import { ArrowDownToLine, BarChart3, ClipboardList, ShieldAlert, ShoppingCart, Users } from 'lucide-react'
import { Badge, PageHeader } from '../components'
import { downloadCsv } from '../data'
import { dashboardError, fetchDashboardActivity, fetchDashboardSummary, formatMinor, statusLabel } from './data'

const riskLevels = ['low', 'medium', 'high', 'unknown']
const riskColors = ['#2e76ed', '#f5b44b', '#ed765e', '#b6c4d5']
const orderStatuses = ['draft', 'pending_approval', 'approved', 'ordered', 'partially_received', 'received', 'cancelled']
const count = (value) => Number.isSafeInteger(value) && value >= 0 ? value : null
const displayCount = (value) => count(value) === null ? '—' : value.toLocaleString()
const dateLabel = (value) => {
  if (!value) return '—'
  const date = new Date(value.length === 10 ? `${value}T12:00:00` : value)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString('en-US', value.length === 10
    ? { month: 'short', day: 'numeric', year: 'numeric' }
    : { month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit' })
}

function useDashboard(workspaceId) {
  const [attempt, setAttempt] = useState(0)
  const [summary, setSummary] = useState({ loading: true })
  const [activity, setActivity] = useState({ loading: true })
  useEffect(() => {
    const controller = new AbortController()
    setSummary({ loading: true }); setActivity({ loading: true })
    function load(fetcher, setPart) {
      fetcher(workspaceId, controller.signal).then((data) => {
        if (!controller.signal.aborted) setPart({ data })
      }).catch((error) => {
        if (!controller.signal.aborted) setPart({ error: dashboardError(error) })
      })
    }
    if (workspaceId) {
      load(fetchDashboardSummary, setSummary)
      load(fetchDashboardActivity, setActivity)
    } else {
      setSummary({ error: 'No workspace is assigned to this account.' })
      setActivity({ error: 'No workspace is assigned to this account.' })
    }
    return () => controller.abort()
  }, [workspaceId, attempt])
  return { summary, activity, retry: () => setAttempt((value) => value + 1) }
}

function Metric({ icon: Icon, label, value, caption, tone }) {
  return <div className="metric-card">
    <div className={`metric-icon icon-${tone}`}><Icon size={20} strokeWidth={1.9} /></div>
    <div className="metric-label">{label}</div><div className="metric-value dashboard-value">{value}</div>
    <div className="metric-foot">{caption}</div>
  </div>
}

function OrderChart({ counts }) {
  const values = orderStatuses.map((status) => count(counts[status]))
  const max = Math.max(1, ...values.filter((value) => value !== null))
  return <section className="panel chart-panel">
    <div className="panel-heading"><div><h2>Purchase order overview</h2><p>Orders by current status</p></div></div>
    <div className="dashboard-bars">
      {orderStatuses.map((status, index) => <div className="dashboard-bar-row" key={status}>
        <span>{statusLabel(status)}</span><div className="dashboard-bar-track"><i style={{ width: `${(values[index] ?? 0) / max * 100}%` }} /></div>
        <strong>{displayCount(values[index])}</strong>
      </div>)}
    </div>
  </section>
}

function RiskOverview({ counts, supplierTotal }) {
  const values = riskLevels.map((level) => count(counts[level]))
  const complete = values.every((value) => value !== null)
  const total = complete ? values.reduce((sum, value) => sum + value, 0) : null
  let offset = 0
  const segments = complete && total ? values.map((value, i) => {
    const start = offset
    offset += value / total * 100
    return `${riskColors[i]} ${start}% ${offset}%`
  }).join(', ') : ''
  return <section className="panel risk-panel">
    <div className="panel-heading"><div><h2>Risk overview</h2><p>Unassessed suppliers count as unknown</p></div><div className="small-icon"><ShieldAlert size={18} /></div></div>
    <div className="donut-wrap"><div className="donut" style={{ background: segments ? `conic-gradient(${segments})` : '#e5edf5' }}>
      <div className="donut-center"><strong>{displayCount(supplierTotal)}</strong><span>Suppliers</span></div>
    </div></div>
    <div className="risk-legend">{riskLevels.map((level, index) => <div key={level}>
      <span><i className="risk-dot" style={{ background: riskColors[index] }} />{statusLabel(level)} risk</span><strong>{displayCount(values[index])}</strong>
    </div>)}</div>
  </section>
}

function RecentRecords({ summary }) {
  const [type, setType] = useState('quotations')
  const rows = type === 'quotations' ? summary.recent_quotations : summary.recent_purchase_orders
  return <section className="panel suppliers-panel">
    <div className="panel-heading"><div><h2>Recent records</h2><p>Latest records in this workspace</p></div>
      <div className="dashboard-tabs" aria-label="Record type">
        {['quotations', 'purchase orders'].map((label) => <button key={label} aria-pressed={type === label} onClick={() => setType(label)}>{statusLabel(label)}</button>)}
      </div>
    </div>
    {rows.length ? <div className="table-scroll"><table><thead><tr><th>Reference</th><th>Supplier ID</th><th>Date</th><th>Status</th><th>Value</th></tr></thead>
      <tbody>{rows.map((row) => <tr key={row.id}><td className="table-strong">{row.reference}</td><td>{row.supplier_id}</td>
        <td>{dateLabel(row.date)}</td><td><Badge>{statusLabel(row.status)}</Badge></td><td>{formatMinor(row.total_minor, row.currency)}</td></tr>)}</tbody>
    </table></div> : <div className="empty-state">No {type} in this workspace yet.</div>}
  </section>
}

function ActivityPanel({ part, retry }) {
  return <section className="panel spaced">
    <div className="panel-heading"><div><h2>Recent activity</h2><p>Stored quotation, order and risk events</p></div></div>
    {part.loading ? <div className="empty-state" role="status">Loading activity…</div>
      : part.error ? <PartError message={part.error} retry={retry} />
        : part.data.length ? <ul className="dashboard-activity">{part.data.map((item, index) => <li key={`${item.type}-${item.entity_id}-${index}`}>
          <span><strong>{statusLabel(item.type)} # {item.entity_id}</strong><small>{statusLabel(item.action)}</small></span>
          <time>{dateLabel(item.occurred_at)}</time>
        </li>)}</ul> : <div className="empty-state">No recent activity in this workspace.</div>}
  </section>
}

function PartError({ message, retry }) {
  return <div className="dashboard-error" role="alert"><span>{message}</span>
    <button className="button secondary" onClick={retry}>Try again</button></div>
}

export function Dashboard({ workspaceId }) {
  const state = useDashboard(workspaceId)
  return <DashboardView {...state} />
}

export function DashboardView({ summary, activity, retry }) {
  const data = summary.data
  const currencies = Object.entries(data?.purchase_order_value_minor_by_currency || {})
  const value = currencies.length === 1 ? formatMinor(currencies[0][1], currencies[0][0]) : currencies.length ? 'Multiple currencies' : '—'
  function exportReport() {
    const rows = [
      ...Object.entries(data.suppliers).map(([key, amount]) => ({ category: 'suppliers', name: key, amount })),
      ...Object.entries(data.boms).map(([key, amount]) => ({ category: 'boms', name: key, amount })),
      ...Object.entries(data.quotations_by_status).map(([key, amount]) => ({ category: 'quotations', name: key, amount })),
      ...Object.entries(data.purchase_orders_by_status).map(([key, amount]) => ({ category: 'purchase_orders', name: key, amount })),
      ...Object.entries(data.supplier_risks_by_level).map(([key, amount]) => ({ category: 'risk', name: key, amount })),
      ...currencies.map(([key, amount]) => ({ category: 'order_value_minor', name: key, amount })),
    ]
    downloadCsv('procureai-workspace-summary.csv', rows)
  }
  return <>
    <PageHeader eyebrow="WORKSPACE OVERVIEW" title="Procurement dashboard" description="Your procurement performance at a glance.">
      <button className="button secondary" disabled={!data} onClick={exportReport}><ArrowDownToLine size={17} /> Export report</button>
    </PageHeader>
    {summary.loading ? <div className="panel dashboard-loading" role="status">Loading workspace dashboard…</div>
      : summary.error ? <PartError message={summary.error} retry={retry} /> : data && <>
        <div className="metrics-grid">
          <Metric icon={BarChart3} label="Purchase order value" value={value} tone="blue"
            caption={currencies.length > 1 ? currencies.map(([currency, amount]) => formatMinor(amount, currency)).join(' · ') : 'All order statuses'} />
          <Metric icon={ClipboardList} label="Open quotations" value={displayCount(data.procurement.open_quotations)} tone="violet" caption="Received or under review" />
          <Metric icon={Users} label="Active suppliers" value={displayCount(data.suppliers.active)} tone="teal" caption={`${displayCount(data.suppliers.inactive)} inactive`} />
          <Metric icon={ShieldAlert} label="High-risk suppliers" value={displayCount(data.supplier_risks_by_level.high)} tone="orange" caption="Latest assessments" />
        </div>
        <div className="dashboard-grid"><OrderChart counts={data.purchase_orders_by_status} /><RiskOverview counts={data.supplier_risks_by_level} supplierTotal={data.suppliers.total} /></div>
        <section className="panel dashboard-summary"><ShoppingCart size={19} /><span>{displayCount(data.boms.total)} BOMs · {displayCount(data.boms.items)} items</span>
          <span>{displayCount(data.procurement.orders_pending_approval)} orders pending approval</span>
          <span>{displayCount(data.procurement.orders_awaiting_receipt)} awaiting receipt</span></section>
        <section className="panel dashboard-summary" aria-label="Quotation status counts">
          <strong>Quotations by status</strong>
          {Object.entries(data.quotations_by_status).map(([status, amount]) => <span key={status}>{statusLabel(status)} · {displayCount(amount)}</span>)}
        </section>
        <RecentRecords summary={data} />
      </>}
    <ActivityPanel part={activity} retry={retry} />
    <div className="page-foot">ProcureAI workspace · Stored workspace records. Supplier information is not externally verified.</div>
  </>
}
