import { test } from 'node:test'
import assert from 'node:assert/strict'
import { randomBytes } from 'node:crypto'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { setCsrfToken } from '../../src/api/client.js'
import {
  changeQuotationStatus, createQuotation, formatMoney, getQuotation, listQuotations, minorToPrice,
  priceToMinor, quoteError, quotePayload, transitions, updateQuotation,
} from '../../src/quotations/api.js'

const json = (data, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
})
const fields = {
  reference: 'DEMO-1', supplier_id: 4, bom_id: null, currency: 'USD', date: '2026-01-01', valid_until: '',
  items: [{ description: 'Demo bracket', quantity: '1.2500', unit: 'pcs', price: '12.34', bom_item_id: null }],
}

test('prices convert exactly to integer minor units and format by currency', () => {
  assert.equal(priceToMinor('0.01'), 1)
  assert.equal(priceToMinor('1234567890.99'), 123456789099)
  assert.equal(priceToMinor('0'), 0)
  assert.equal(minorToPrice(1234), '12.34')
  assert.match(formatMoney(1234, 'EUR'), /12.34/)
  assert.equal(formatMoney(Number.MAX_SAFE_INTEGER + 1, 'USD'), 'Unavailable')
  for (const value of ['', '-1', '1.234', '1e3', '10000000000.01']) assert.throws(() => priceToMinor(value))
})

test('validates draft payloads, dates, quantities and linked items', () => {
  const payload = quotePayload(fields)
  assert.equal(payload.items[0].unit_price_minor, 1234)
  assert.equal(payload.items[0].quantity, '1.2500')
  assert.equal(payload.supplier_id, 4)
  const edit = quotePayload(fields, true)
  assert.equal('supplier_id' in edit, false)
  assert.equal('bom_id' in edit, false)
  assert.throws(() => quotePayload({ ...fields, supplier_id: null }))
  assert.throws(() => quotePayload({ ...fields, valid_until: '2025-12-31' }))
  assert.throws(() => quotePayload({ ...fields, items: [{ ...fields.items[0], quantity: '0' }] }))
  assert.throws(() => quotePayload({ ...fields, items: [{ ...fields.items[0], price: '' }] }))
  const linked = { ...fields.items[0], bom_item_id: 2 }
  assert.throws(() => quotePayload({ ...fields, items: [linked, linked] }))
  assert.deepEqual(transitions.under_review, ['accepted', 'rejected'])
  assert.deepEqual(transitions.accepted, [])
})

test('list, detail, create, edit and status use scoped cookie and CSRF requests', async () => {
  const original = globalThis.fetch
  const token = randomBytes(24).toString('hex')
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options })
    if (url.pathname.endsWith('/csrf')) return json({ csrf_token: token })
    if (url.pathname === '/api/v1/quotations' && options.method === 'GET') return json({ items: [], total: 0, offset: 20, limit: 20 })
    return json({ id: 3, items: [] })
  }
  try {
    setCsrfToken(null)
    await listQuotations(7, 20)
    await getQuotation(7, 3)
    await createQuotation(7, quotePayload(fields))
    await updateQuotation(7, 3, quotePayload(fields, true))
    await changeQuotationStatus(7, 3, 'received')
    const requests = calls.filter(({ url }) => !url.pathname.endsWith('/csrf'))
    assert.deepEqual(requests.map(({ options }) => options.method), ['GET', 'GET', 'POST', 'PATCH', 'POST'])
    assert.ok(requests.every(({ url, options }) => url.searchParams.get('workspace_id') === '7' && options.credentials === 'include'))
    assert.ok(requests.slice(2).every(({ options }) => options.headers['X-CSRF-Token'] === token))
    assert.equal(requests[4].url.pathname, '/api/v1/quotations/3/status')
    assert.deepEqual(JSON.parse(requests[4].options.body), { status: 'received' })
    await assert.rejects(listQuotations(null))
    await assert.rejects(getQuotation(7, -1))
  } finally { setCsrfToken(null); globalThis.fetch = original }
})

test('reports conflicts, invalid responses and workspace access errors', async () => {
  const original = globalThis.fetch
  try {
    globalThis.fetch = async () => json({})
    await assert.rejects(listQuotations(1), /Invalid quotation list/)
    await assert.rejects(getQuotation(1, 1), /Invalid quotation detail/)
    globalThis.fetch = async () => json({ detail: 'Only draft quotations can be edited' }, 409)
    await assert.rejects(listQuotations(1), (e) => /draft/.test(quoteError(e)))
    assert.match(quoteError({ status: 403 }), /role/)
    assert.match(quoteError({ status: 404 }), /workspace/)
    assert.match(quoteError({ status: 422, details: [{ loc: ['body', 'items', 0, 'quantity'], msg: 'Must be positive' }] }), /items.0.quantity/)
  } finally { globalThis.fetch = original }
})

test('quotation page and register render permissions, loading, empty and error states', async () => {
  const server = await createServer({ configFile: false, appType: 'custom',
    optimizeDeps: { noDiscovery: true, include: [] }, server: { middlewareMode: true, watch: null, ws: false } })
  try {
    const { QuotationsPage, QuoteRegister } = await server.ssrLoadModule('/src/quotations/QuotationsPage.jsx')
    const render = (component, props) => renderToStaticMarkup(React.createElement(component, props))
    assert.match(render(QuotationsPage, { workspaceId: 1, canManage: true }), /Create quotation/)
    assert.doesNotMatch(render(QuotationsPage, { workspaceId: 1, canManage: false }), /Create quotation/)
    assert.match(render(QuoteRegister, { part: { loading: true } }), /Loading quotations/)
    assert.match(render(QuoteRegister, { part: { error: 'Failed' } }), /Try again/)
    assert.match(render(QuoteRegister, { part: { data: { items: [], total: 0, offset: 0, limit: 20 } }, query: '', status: '' }), /No quotations/)
    const page = { items: [{ id: 1, reference: 'DEMO-1', supplier_id: 4, total_minor: 1234, currency: 'USD', date: '2026-01-01', status: 'draft' }], total: 21, offset: 0, limit: 20 }
    assert.match(render(QuoteRegister, { part: { data: page }, query: 'DEMO', status: '' }), /DEMO-1/)
    assert.match(render(QuoteRegister, { part: { data: page }, query: '', status: 'accepted' }), /No quotations match/)
  } finally { await server.close() }
})
