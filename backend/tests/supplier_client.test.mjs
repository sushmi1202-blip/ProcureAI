import { test } from 'node:test'
import assert from 'node:assert/strict'
import { randomBytes } from 'node:crypto'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { setCsrfToken } from '../../src/api/client.js'
import { createSupplier, getSupplier, listSuppliers, supplierError, supplierPayload, updateSupplier } from '../../src/suppliers/api.js'

const json = (data, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
})
const supplier = { id: 3, workspace_id: 7, name: 'Demo Parts', category: 'Parts', lead_days: null, score: 0, status: 'active' }

test('list forwards search, category, status and pagination within the workspace', async () => {
  const original = globalThis.fetch
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options })
    return json({ items: [supplier], total: 21, offset: 20, limit: 20 })
  }
  try {
    const page = await listSuppliers(7, { q: ' Demo ', category: ' Parts ', status: 'active', offset: 20, limit: 20 })
    assert.equal(page.total, 21)
    const { url, options } = calls[0]
    for (const [key, value] of Object.entries({ workspace_id: '7', q: 'Demo', category: 'Parts', status: 'active', offset: '20', limit: '20' })) {
      assert.equal(url.searchParams.get(key), value)
    }
    assert.equal(options.credentials, 'include')
    await assert.rejects(listSuppliers(null))
    assert.equal(calls.length, 1)
  } finally { globalThis.fetch = original }
})

test('details, create, edit and deactivate use scoped requests and CSRF', async () => {
  const original = globalThis.fetch
  const token = randomBytes(24).toString('hex')
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options })
    return url.pathname.endsWith('/csrf') ? json({ csrf_token: token }) : json(supplier)
  }
  try {
    setCsrfToken(null)
    await getSupplier(7, 3)
    await createSupplier(7, { name: 'Demo Parts', category: 'Parts' })
    await updateSupplier(7, 3, { score: 12 })
    await updateSupplier(7, 3, { status: 'inactive' })
    const requests = calls.filter(({ url }) => !url.pathname.endsWith('/csrf'))
    assert.deepEqual(requests.map(({ options }) => options.method), ['GET', 'POST', 'PATCH', 'PATCH'])
    assert.ok(requests.every(({ url, options }) => url.searchParams.get('workspace_id') === '7' && options.credentials === 'include'))
    assert.ok(requests.slice(1).every(({ options }) => options.headers['X-CSRF-Token'] === token))
    assert.deepEqual(JSON.parse(requests[3].options.body), { status: 'inactive' })
    await assert.rejects(getSupplier(7, -1))
  } finally { setCsrfToken(null); globalThis.fetch = original }
})

test('validates optional fields and reports access, conflict and network errors', async () => {
  assert.deepEqual(supplierPayload({ name: ' Demo ', category: ' Parts ', lead_days: '', score: '0' }),
    { name: 'Demo', category: 'Parts', lead_days: null, score: 0 })
  assert.throws(() => supplierPayload({ name: '', category: 'Parts' }))
  assert.throws(() => supplierPayload({ name: 'Demo', category: 'Parts', lead_days: '-1' }))
  assert.throws(() => supplierPayload({ name: 'Demo', category: 'Parts', score: '101' }))
  assert.match(supplierError({ status: 403 }), /role/)
  assert.match(supplierError({ status: 409 }), /conflicts/)
  assert.match(supplierError({ status: 0 }), /backend/)
  const original = globalThis.fetch
  try {
    globalThis.fetch = async () => json({})
    await assert.rejects(listSuppliers(7), /Invalid supplier page/)
    globalThis.fetch = async () => json({ detail: 'Not found' }, 404)
    await assert.rejects(getSupplier(7, 9), (error) => error.status === 404)
  } finally { globalThis.fetch = original }
})

test('directory renders read-only roles, admin actions, empty and error states', async () => {
  const server = await createServer({ configFile: false, appType: 'custom',
    optimizeDeps: { noDiscovery: true, include: [] }, server: { middlewareMode: true, watch: null, ws: false } })
  try {
    const { SupplierDirectory, SuppliersPage } = await server.ssrLoadModule('/src/suppliers/SuppliersPage.jsx')
    const render = (props) => renderToStaticMarkup(React.createElement(SupplierDirectory, {
      page: { items: [supplier], total: 1, offset: 0, limit: 20 }, ...props,
    }))
    const readOnly = render({ canManage: false })
    assert.match(readOnly, /View/)
    assert.doesNotMatch(readOnly, /Deactivate|>Edit</)
    assert.match(render({ canManage: true }), /Deactivate/)
    assert.match(render({ canManage: true }), />Edit</)
    assert.match(render({ loading: true }), /Loading suppliers/)
    assert.match(render({ error: 'Request failed' }), /Try again/)
    assert.match(render({ page: { items: [], total: 0, offset: 0, limit: 20 } }), /No suppliers/)
    assert.match(render({ page: { items: [supplier], total: 21, offset: 0, limit: 20 } }), /Next/)
    assert.match(renderToStaticMarkup(React.createElement(SuppliersPage, { workspaceId: 7, canManage: true })), /Add supplier/)
    assert.doesNotMatch(renderToStaticMarkup(React.createElement(SuppliersPage, { workspaceId: 7, canManage: false })), /Add supplier/)
  } finally { await server.close() }
})
