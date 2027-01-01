import { test } from 'node:test'
import assert from 'node:assert/strict'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import {
  dashboardError, fetchDashboardActivity, fetchDashboardSummary, formatMinor, statusLabel,
} from '../../src/dashboard/data.js'
import { ApiError } from '../../src/api/client.js'

const empty = {
  suppliers: { total: 0, active: 0, inactive: 0 }, boms: { total: 0, items: 0 },
  quotations_by_status: { draft: 0, received: 0, under_review: 0 },
  purchase_orders_by_status: { draft: 0, pending_approval: 0, approved: 0, ordered: 0, partially_received: 0, received: 0, cancelled: 0 },
  purchase_order_value_minor_by_currency: {}, supplier_risks_by_level: { low: 0, medium: 0, high: 0, unknown: 0 },
  procurement: { open_quotations: 0, orders_pending_approval: 0, orders_awaiting_receipt: 0 },
  recent_quotations: [], recent_purchase_orders: [],
}
const json = (data, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
})

test('summary and activity request the selected workspace with cookies', async () => {
  const original = globalThis.fetch
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options })
    return json(url.pathname.endsWith('/summary') ? empty : { items: [] })
  }
  try {
    assert.deepEqual(await fetchDashboardSummary(17), empty)
    assert.deepEqual(await fetchDashboardActivity(17), [])
    assert.deepEqual(calls.map(({ url }) => url.pathname), ['/api/v1/dashboard/summary', '/api/v1/dashboard/activity'])
    assert.ok(calls.every(({ url, options }) => url.searchParams.get('workspace_id') === '17' && options.credentials === 'include'))
    await assert.rejects(fetchDashboardSummary(undefined), ApiError)
    assert.equal(calls.length, 2)
  } finally { globalThis.fetch = original }
})

test('invalid responses and access errors do not become fabricated values', async () => {
  const original = globalThis.fetch
  try {
    globalThis.fetch = async () => json({})
    await assert.rejects(fetchDashboardSummary(1), /incomplete/)
    await assert.rejects(fetchDashboardActivity(1), /incomplete/)
    globalThis.fetch = async () => json({ detail: 'Workspace not found' }, 404)
    await assert.rejects(fetchDashboardSummary(2), (e) => /access/.test(dashboardError(e)))
    assert.match(dashboardError(new ApiError('offline')), /backend/)
    assert.equal(formatMinor(12345, 'USD').includes('123.45'), true)
    assert.equal(formatMinor(null, 'USD'), 'Unavailable')
    assert.equal(statusLabel('pending_approval'), 'Pending Approval')
  } finally { globalThis.fetch = original }
})

test('expired session signals the existing authentication handler', async () => {
  const originalFetch = globalThis.fetch
  const originalWindow = globalThis.window
  const events = []
  globalThis.window = { dispatchEvent: (event) => events.push(event.type) }
  globalThis.fetch = async () => json({ detail: 'Authentication required' }, 401)
  try {
    await assert.rejects(fetchDashboardActivity(1), (e) => e.status === 401)
    assert.deepEqual(events, ['procureai:session-expired'])
  } finally {
    globalThis.fetch = originalFetch
    if (originalWindow === undefined) delete globalThis.window
    else globalThis.window = originalWindow
  }
})

test('dashboard renders loading, errors, empty records and stored data', async () => {
  const server = await createServer({ configFile: false, appType: 'custom',
    optimizeDeps: { noDiscovery: true, include: [] }, server: { middlewareMode: true, watch: null, ws: false } })
  try {
    const { DashboardView } = await server.ssrLoadModule('/src/dashboard/Dashboard.jsx')
    const render = (summary, activity) => renderToStaticMarkup(React.createElement(DashboardView, { summary, activity, retry() {} }))
    const loading = render({ loading: true }, { loading: true })
    assert.match(loading, /Loading workspace dashboard/)
    assert.match(loading, /Loading activity/)
    const error = render({ error: 'Cannot reach the backend.' }, { error: 'Activity failed.' })
    assert.match(error, /role="alert"/)
    assert.match(error, /Try again/)
    const blank = render({ data: empty }, { data: [] })
    assert.match(blank, /No quotations/)
    assert.match(blank, /No recent activity/)
    const populated = render({ data: { ...empty, suppliers: { total: 1, active: 1, inactive: 0 },
      recent_quotations: [{ id: 1, reference: 'DEMO-Q-1', supplier_id: 7, date: '2026-01-01', status: 'received', currency: 'USD', total_minor: 12345 }],
    } }, { data: [{ type: 'quotation', entity_id: 1, action: 'created', occurred_at: '2026-01-01T12:00:00Z' }] })
    assert.match(populated, /DEMO-Q-1/)
    assert.match(populated, /123.45/)
    assert.match(populated, /Recent activity/)
  } finally { await server.close() }
})
