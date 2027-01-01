import { test } from 'node:test'
import assert from 'node:assert/strict'
import { File } from 'node:buffer'
import { randomBytes } from 'node:crypto'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { setCsrfToken } from '../../src/api/client.js'
import { MAX_BOM_BYTES, bomError, getBom, importBom, listBoms, previewBom, validateBomFile } from '../../src/boms/api.js'

const json = (data, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
})
const csv = () => new File(['name,quantity,unit\nDemo bracket,12,pcs'], 'demo.csv', { type: 'text/csv' })
const xlsx = () => new File(['test workbook bytes'], 'demo.xlsx', {
  type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
})

test('validates file extensions, MIME types, empty files and size', async () => {
  assert.equal(validateBomFile(csv()), null)
  assert.equal(validateBomFile(xlsx()), null)
  assert.match(validateBomFile(new File(['x'], 'demo.xls')), /Only CSV/)
  assert.match(validateBomFile(new File(['x'], 'demo.csv', { type: 'application/zip' })), /type/)
  assert.match(validateBomFile(new File([], 'demo.csv')), /empty/)
  assert.match(validateBomFile({ name: 'demo.csv', type: 'text/csv', size: MAX_BOM_BYTES + 1 }), /5 MB/)
  await assert.rejects(previewBom(1, new File(['x'], 'demo.exe')), (error) => error.status === 422)
})

test('CSV and XLSX previews use multipart, session cookies and CSRF', async () => {
  const original = globalThis.fetch
  const csrf = randomBytes(24).toString('hex')
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options })
    return url.pathname.endsWith('/csrf') ? json({ csrf_token: csrf }) : json({
      filename: options.body.get('file').name, valid: true,
      rows: [{ row: 2, name: 'Demo bracket', quantity: '12', unit: 'pcs' }], errors: [], preview_token: 'test-preview-placeholder',
    })
  }
  try {
    setCsrfToken(null)
    assert.equal((await previewBom(7, csv())).rows[0].quantity, '12')
    assert.equal((await previewBom(7, xlsx())).filename, 'demo.xlsx')
    const uploads = calls.filter(({ url }) => url.pathname.endsWith('/preview'))
    assert.equal(uploads.length, 2)
    for (const { url, options } of uploads) {
      assert.equal(url.searchParams.get('workspace_id'), '7')
      assert.equal(options.credentials, 'include')
      assert.ok(options.body instanceof FormData)
      assert.equal(options.headers['Content-Type'], undefined)
      assert.equal(options.headers['X-CSRF-Token'], csrf)
    }
  } finally { setCsrfToken(null); globalThis.fetch = original }
})

test('row errors remain visible and invalid previews cannot be imported', async () => {
  const original = globalThis.fetch
  const invalid = { filename: 'demo.csv', valid: false, rows: [],
    errors: [{ row: 2, field: 'quantity', message: 'Quantity must be positive.' }], errors_truncated: false }
  globalThis.fetch = async (url) => url.pathname.endsWith('/csrf') ? json({ csrf_token: 'test-only' }) : json(invalid)
  try {
    setCsrfToken(null)
    const result = await previewBom(1, csv())
    assert.equal(result.valid, false)
    assert.equal(result.errors[0].row, 2)
    await assert.rejects(importBom(1, 'Demo', ''), (error) => error.status === 422)
    assert.match(bomError({ status: 413 }), /limits/)
    assert.match(bomError({ status: 403 }), /role/)
    assert.match(bomError({ status: 404 }), /expired/)
  } finally { setCsrfToken(null); globalThis.fetch = original }
})

test('import, pagination and details use the selected workspace', async () => {
  const original = globalThis.fetch
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options })
    if (url.pathname.endsWith('/csrf')) return json({ csrf_token: 'test-only' })
    if (url.pathname.endsWith('/boms')) return json({ items: [], total: 0, offset: 20, limit: 20 })
    return json({ id: 3, name: 'Demo', items: [] })
  }
  try {
    setCsrfToken(null)
    await importBom(7, ' Demo ', 'test-preview-placeholder')
    await listBoms(7, 20)
    await getBom(7, 3)
    const scoped = calls.filter(({ url }) => !url.pathname.endsWith('/csrf'))
    assert.deepEqual(scoped.map(({ options }) => options.method), ['POST', 'GET', 'GET'])
    assert.ok(scoped.every(({ url }) => url.searchParams.get('workspace_id') === '7'))
    assert.deepEqual(JSON.parse(scoped[0].options.body), { name: 'Demo', preview_token: 'test-preview-placeholder' })
    assert.equal(scoped[1].url.searchParams.get('offset'), '20')
    await assert.rejects(getBom(7, -1))
    await assert.rejects(listBoms(null))
  } finally { setCsrfToken(null); globalThis.fetch = original }
})

test('BOM UI supports read-only, upload, loading, error and empty states', async () => {
  const server = await createServer({ configFile: false, appType: 'custom',
    optimizeDeps: { noDiscovery: true, include: [] }, server: { middlewareMode: true, watch: null, ws: false } })
  try {
    const { BomPage, BomList } = await server.ssrLoadModule('/src/boms/BomPage.jsx')
    const render = (component, props) => renderToStaticMarkup(React.createElement(component, props))
    assert.match(render(BomPage, { workspaceId: 1, canWrite: true }), /Browse files/)
    const viewer = render(BomPage, { workspaceId: 1, canWrite: false })
    assert.match(viewer, /role can view/)
    assert.doesNotMatch(viewer, /Browse files/)
    assert.match(render(BomList, { part: { loading: true } }), /Loading BOMs/)
    assert.match(render(BomList, { part: { error: 'Failed' } }), /Try again/)
    assert.match(render(BomList, { part: { data: { items: [], total: 0, offset: 0, limit: 20 } } }), /No BOMs/)
  } finally { await server.close() }
})
