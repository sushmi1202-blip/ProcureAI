import { test } from 'node:test'
import assert from 'node:assert/strict'
import { randomBytes } from 'node:crypto'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { setCsrfToken } from '../../src/api/client.js'
import { formatMoney } from '../../src/quotations/api.js'
import { availableStatuses, changeOrderStatus, createOrder, eligibleQuotations, getOrder, listOrders,
  orderError, updateOrderDate } from '../../src/purchase-orders/api.js'

const json = (data, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
})

test('status choices respect backend approval and cancellation rules', () => {
  assert.deepEqual(availableStatuses('draft', false), ['pending_approval', 'cancelled'])
  assert.deepEqual(availableStatuses('pending_approval', false), ['cancelled'])
  assert.deepEqual(availableStatuses('pending_approval', true), ['approved', 'cancelled'])
  assert.deepEqual(availableStatuses('approved', false), ['ordered'])
  assert.deepEqual(availableStatuses('ordered', false), ['partially_received', 'received'])
  assert.ok(availableStatuses('ordered', true).includes('cancelled'))
  assert.deepEqual(availableStatuses('received', true), [])
})

test('scoped order requests use CSRF and never send editable prices', async () => {
  const original = globalThis.fetch
  const token = randomBytes(24).toString('hex')
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options })
    if (url.pathname.endsWith('/csrf')) return json({ csrf_token: token })
    if (url.pathname === '/api/v1/purchase-orders' && options.method === 'GET') return json({ items: [], total: 0, offset: 20, limit: 20 })
    return json({ id: 3, items: [] })
  }
  try {
    setCsrfToken(null)
    await listOrders(7, 20)
    await getOrder(7, 3)
    await createOrder(7, 8, '2026-01-01')
    await updateOrderDate(7, 3, '2026-01-02')
    await changeOrderStatus(7, 3, 'pending_approval')
    const scoped = calls.filter(({ url }) => !url.pathname.endsWith('/csrf'))
    assert.deepEqual(scoped.map(({ options }) => options.method), ['GET', 'GET', 'POST', 'PATCH', 'POST'])
    assert.ok(scoped.every(({ url, options }) => url.searchParams.get('workspace_id') === '7' && options.credentials === 'include'))
    assert.ok(scoped.slice(2).every(({ options }) => options.headers['X-CSRF-Token'] === token))
    assert.deepEqual(JSON.parse(scoped[2].options.body), { quotation_id: 8, date: '2026-01-01' })
    assert.deepEqual(JSON.parse(scoped[3].options.body), { date: '2026-01-02' })
    assert.equal(scoped[4].url.pathname, '/api/v1/purchase-orders/3/status')
    assert.deepEqual(JSON.parse(scoped[4].options.body), { status: 'pending_approval' })
    await assert.rejects(createOrder(7, -1))
    await assert.rejects(getOrder(null, 3))
  } finally { setCsrfToken(null); globalThis.fetch = original }
})

test('eligible quotations exclude unaccepted and already ordered records across pages', async () => {
  const original = globalThis.fetch
  globalThis.fetch = async (url) => {
    const offset = Number(url.searchParams.get('offset'))
    const orders = url.pathname.endsWith('/purchase-orders')
    const items = orders ? [{ id: 1, quotation_id: 2 }] :
      offset === 0 ? [{ id: 2, status: 'accepted' }, { id: 3, status: 'draft' }] : [{ id: 4, status: 'accepted' }]
    return json({ items, offset, limit: 100, total: orders ? 1 : 3 })
  }
  try {
    assert.deepEqual((await eligibleQuotations(7)).map((q) => q.id), [4])
    globalThis.fetch = async () => json({ items: [], offset: 0, limit: 100, total: 2 })
    await assert.rejects(eligibleQuotations(7), /Pagination/)
  } finally { globalThis.fetch = original }
})

test('errors and monetary values remain explicit', async () => {
  assert.match(orderError({ status: 409, message: 'Already exists' }), /Already exists/)
  assert.match(orderError({ status: 403 }), /role/)
  assert.match(orderError({ status: 404 }), /workspace/)
  assert.match(formatMoney(12345, 'INR'), /123.45/)
  assert.equal(formatMoney(Number.MAX_SAFE_INTEGER + 1, 'USD'), 'Unavailable')
  const original = globalThis.fetch
  try {
    globalThis.fetch = async () => json({})
    await assert.rejects(listOrders(1), /Invalid order list/)
    await assert.rejects(getOrder(1, 1), /Invalid order detail/)
  } finally { globalThis.fetch = original }
})

test('order page renders permissions, loading, empty and error states', async () => {
  const server = await createServer({ configFile: false, appType: 'custom',
    optimizeDeps: { noDiscovery: true, include: [] }, server: { middlewareMode: true, watch: null, ws: false } })
  try {
    const { PurchaseOrdersPage, OrderRegister } = await server.ssrLoadModule('/src/purchase-orders/PurchaseOrdersPage.jsx')
    const render = (component, props) => renderToStaticMarkup(React.createElement(component, props))
    assert.match(render(PurchaseOrdersPage, { workspaceId: 1, canManage: true, canApprove: true }), /Create order/)
    assert.doesNotMatch(render(PurchaseOrdersPage, { workspaceId: 1, canManage: false }), /Create order/)
    assert.match(render(OrderRegister, { part: { loading: true } }), /Loading purchase orders/)
    assert.match(render(OrderRegister, { part: { error: 'Failed' } }), /Try again/)
    assert.match(render(OrderRegister, { part: { data: { items: [], total: 0, offset: 0, limit: 20 } }, query: '', status: '' }), /No purchase orders/)
    const page = { items: [{ id: 1, reference: 'PO-DEMO', supplier_id: 4, quotation_id: 2, total_minor: 12345,
      currency: 'EUR', date: '2026-01-01', status: 'draft' }], total: 21, offset: 0, limit: 20 }
    assert.match(render(OrderRegister, { part: { data: page }, query: 'PO-DEMO', status: '' }), /123.45/)
    assert.match(render(OrderRegister, { part: { data: page }, query: '', status: 'received' }), /No orders match/)
  } finally { await server.close() }
})
