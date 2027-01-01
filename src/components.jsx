import React, { useState } from 'react'
import { ArrowDownRight, ArrowUpRight, ChevronDown, ChevronRight, CircleAlert, MoreHorizontal, ShieldAlert } from 'lucide-react'
import { money, suppliers } from './data'

export function Badge({ children, tone = 'neutral' }) {
  return <span className={`badge badge-${tone}`}><span className="badge-dot" />{children}</span>
}

export function SupplierMark({ supplier }) {
  return <span className={`supplier-mark mark-${supplier.color}`}>{supplier.initials}</span>
}

export function PageHeader({ eyebrow, title, description, children }) {
  return <div className="page-heading"><div>{eyebrow && <div className="eyebrow">{eyebrow}</div>}<h1>{title}</h1><p>{description}</p></div>{children && <div className="heading-actions">{children}</div>}</div>
}

export function MetricCard({ icon: Icon, label, value, change, tone, down = false, caption = 'vs. last month' }) {
  const Arrow = down ? ArrowDownRight : ArrowUpRight
  return <div className="metric-card">
    <div className={`metric-icon icon-${tone}`}><Icon size={20} strokeWidth={1.9} /></div>
    <div className="metric-label">{label}</div>
    <div className="metric-value">{value}</div>
    <div className="metric-foot"><span className={`change change-${tone === 'orange' ? 'warn' : 'good'}`}><Arrow size={14} />{change}</span><span>{caption}</span></div>
  </div>
}

const chartData = {
  'Last 6 months': { labels: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun'], current: [32, 45, 40, 62, 57, 78], previous: [23, 29, 33, 37, 43, 48] },
  'Last 3 months': { labels: ['Apr', 'May', 'Jun'], current: [62, 57, 78], previous: [37, 43, 48] },
  'Last 12 months': { labels: ['Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun'], current: [18, 23, 21, 28, 24, 31, 32, 45, 40, 62, 57, 78], previous: [14, 16, 19, 17, 21, 22, 23, 29, 33, 37, 43, 48] },
}

function smoothPath(values) {
  const points = values.map((v, i) => [8 + i * 584 / (values.length - 1), 174 - v * 1.74])
  let d = `M ${points[0][0]} ${points[0][1]}`
  for (let i = 1; i < points.length; i++) {
    const [x0, y0] = points[i - 1], [x, y] = points[i], mid = (x0 + x) / 2
    d += ` C ${mid} ${y0}, ${mid} ${y}, ${x} ${y}`
  }
  return d
}

export function SpendChart() {
  const [range, setRange] = useState('Last 6 months')
  const [active, setActive] = useState(null)
  const data = chartData[range]
  const line = smoothPath(data.current)
  return <section className="panel chart-panel">
    <div className="panel-heading"><div><h2>Spend analytics</h2><p>Procurement spend over time</p></div>
      <label className="select-wrap"><select aria-label="Chart time range" value={range} onChange={(e) => { setRange(e.target.value); setActive(null) }}>{Object.keys(chartData).map((r) => <option key={r}>{r}</option>)}</select><ChevronDown size={15} /></label>
    </div>
    <div className="chart-legend"><span><i className="legend-line" />Current period</span><span><i className="legend-dash" />Previous period</span></div>
    <div className="chart-area">
      <div className="y-labels"><span>$100k</span><span>$75k</span><span>$50k</span><span>$25k</span><span>$0</span></div>
      <div className="plot">
        <svg viewBox="0 0 600 180" preserveAspectRatio="none" role="img" aria-label="Demo procurement spend chart">
          <defs><linearGradient id="spend-fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#377cf6" stopOpacity=".22" /><stop offset="100%" stopColor="#377cf6" stopOpacity=".015" /></linearGradient></defs>
          {[0, 45, 90, 135, 174].map((y) => <line key={y} x1="0" x2="600" y1={y} y2={y} stroke="#e6edf5" strokeDasharray="4 4" />)}
          <path d={`${line} L 592 174 L 8 174 Z`} fill="url(#spend-fill)" />
          <path d={smoothPath(data.previous)} fill="none" stroke="#9bb7dc" strokeWidth="2" strokeDasharray="6 5" vectorEffect="non-scaling-stroke" />
          <path d={line} fill="none" stroke="#2869e8" strokeWidth="3" vectorEffect="non-scaling-stroke" strokeLinecap="round" />
          {data.current.map((v, i) => <g key={i} onMouseEnter={() => setActive(i)} onMouseLeave={() => setActive(null)}>
            <circle cx={8 + i * 584 / (data.current.length - 1)} cy={174 - v * 1.74} r="12" fill="transparent" />
            <circle cx={8 + i * 584 / (data.current.length - 1)} cy={174 - v * 1.74} r={active === i ? 5 : 3.5} fill="#fff" stroke="#2869e8" strokeWidth="2" vectorEffect="non-scaling-stroke" />
          </g>)}
        </svg>
        {active !== null && <div className="chart-tooltip" style={{ left: `${Math.min(88, Math.max(5, active * 100 / (data.current.length - 1)))}%` }}>{data.labels[active]} · ${data.current[active]}k</div>}
        <div className="x-labels">{data.labels.map((l, i) => <span key={i}>{l}</span>)}</div>
      </div>
    </div>
  </section>
}

export function RiskPanel({ navigate }) {
  return <section className="panel risk-panel">
    <div className="panel-heading"><div><h2>Risk overview</h2><p>Supplier risk distribution</p></div><div className="small-icon"><ShieldAlert size={18} /></div></div>
    <div className="donut-wrap"><div className="donut"><div className="donut-center"><strong>18</strong><span>Suppliers</span></div></div></div>
    <div className="risk-legend">
      {[['Low risk', '12', 'low'], ['Medium risk', '4', 'medium'], ['High risk', '2', 'high']].map(([label, count, tone]) => <div key={label}><span><i className={`risk-dot ${tone}`} />{label}</span><strong>{count}</strong></div>)}
    </div>
    <button className="text-link risk-link" onClick={() => navigate('risk')}>View risk details <ChevronRight size={16} /></button>
  </section>
}

export function SupplierTable({ navigate, rows = suppliers, compact = false, onSelect }) {
  return <div className="table-scroll"><table><thead><tr><th>Supplier</th><th>Category</th><th>Spend</th><th>Performance</th><th>Risk level</th><th><span className="sr-only">Action</span></th></tr></thead>
    <tbody>{rows.map((s) => <tr key={s.id}>
      <td><div className="supplier-cell"><SupplierMark supplier={s} /><div><strong>{s.name}</strong><small>{s.id}</small></div></div></td>
      <td>{s.category}</td><td className="table-strong">{money(s.spend)}</td>
      <td><div className="score"><span className="score-track"><i style={{ width: `${s.score}%` }} /></span><strong>{s.score}%</strong></div></td>
      <td><Badge tone={s.risk.toLowerCase()}>{s.risk}</Badge></td>
      <td><button className="icon-button small" aria-label={`View ${s.name}`} onClick={() => onSelect ? onSelect(s) : navigate('suppliers')}><MoreHorizontal size={18} /></button></td>
    </tr>)}</tbody></table>{rows.length === 0 && <div className="empty-state">No suppliers match your search.</div>}</div>
}

export function Notice({ children }) {
  return <div className="notice"><CircleAlert size={18} /><span>{children}</span></div>
}
