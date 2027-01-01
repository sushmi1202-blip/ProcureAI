export const suppliers = [
  { id: 'SUP-001', name: 'Atlas Industrial Co.', initials: 'AI', color: 'blue', category: 'Steel components', spend: 284500, score: 96, lead: 12, risk: 'Low', status: 'Active' },
  { id: 'SUP-002', name: 'Northstar Metals', initials: 'NM', color: 'violet', category: 'Raw materials', spend: 216800, score: 91, lead: 16, risk: 'Low', status: 'Active' },
  { id: 'SUP-003', name: 'Meridian Supply', initials: 'MS', color: 'teal', category: 'Electrical parts', spend: 173200, score: 84, lead: 21, risk: 'Medium', status: 'Active' },
  { id: 'SUP-004', name: 'Summit Components', initials: 'SC', color: 'amber', category: 'Machined parts', spend: 128600, score: 72, lead: 28, risk: 'High', status: 'Active' },
  { id: 'SUP-005', name: 'Cobalt Fasteners', initials: 'CF', color: 'slate', category: 'Fasteners', spend: 98700, score: 88, lead: 14, risk: 'Low', status: 'Active' },
]

export const quotations = [
  { id: 'QT-2048', supplier: 'Atlas Industrial Co.', item: 'Steel mounting brackets', amount: 18400, date: '2026-06-24', status: 'Under review' },
  { id: 'QT-2047', supplier: 'Northstar Metals', item: 'Cold rolled steel sheets', amount: 32750, date: '2026-06-23', status: 'Received' },
  { id: 'QT-2046', supplier: 'Meridian Supply', item: 'Industrial relay modules', amount: 12600, date: '2026-06-21', status: 'Received' },
  { id: 'QT-2045', supplier: 'Summit Components', item: 'CNC machined housings', amount: 21900, date: '2026-06-19', status: 'Pending' },
]

export const orders = [
  { id: 'PO-1086', supplier: 'Atlas Industrial Co.', item: 'Steel mounting brackets', amount: 18400, date: '2026-06-26', status: 'Approved' },
  { id: 'PO-1085', supplier: 'Northstar Metals', item: 'Cold rolled steel sheets', amount: 32750, date: '2026-06-22', status: 'In transit' },
  { id: 'PO-1084', supplier: 'Cobalt Fasteners', item: 'Hex head fasteners', amount: 8600, date: '2026-06-18', status: 'Delivered' },
]

export const initialBom = [
  { name: 'Steel mounting bracket', quantity: 120, unit: 'pcs' },
  { name: 'Hex head fastener', quantity: 500, unit: 'pcs' },
  { name: 'Industrial relay module', quantity: 40, unit: 'pcs' },
]

export const money = (value) => new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(value)
export const displayDate = (value) => new Date(`${value}T12:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })

export function downloadCsv(filename, rows) {
  if (!rows.length) return
  const keys = Object.keys(rows[0])
  const escape = (value) => `"${String(value ?? '').replaceAll('"', '""')}"`
  const csv = [keys.map(escape).join(','), ...rows.map((row) => keys.map((key) => escape(row[key])).join(','))].join('\n')
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}
