import { test } from 'node:test'
import assert from 'node:assert/strict'
import { randomBytes } from 'node:crypto'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { setCsrfToken } from '../../src/api/client.js'
import { assessRisk, getRisk, listRisks, riskError } from '../../src/risks/api.js'

const json = (data, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
})
const assessment = { id: 5, supplier_id: 3, supplier_name: 'Demo supplier', level: 'unknown',
  reason: 'Insufficient information', assessed_at: '2026-01-01T12:00:00Z', details: null }

test('risk list, detail and assessment use the active workspace and CSRF', async () => {
  const original = globalThis.fetch
  const token = randomBytes(24).toString('hex')
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options })
    if (url.pathname.endsWith('/csrf')) return json({ csrf_token: token })
    if (url.pathname === '/api/v1/risks') return json({ items: [assessment], total: 1, offset: 0, limit: 20 })
    return json(assessment)
  }
  try {
    setCsrfToken(null)
    assert.equal((await listRisks(7, { supplierId: 3, level: 'unknown', offset: 0 })).items[0].level, 'unknown')
    await getRisk(7, 5)
    await assessRisk(7, 3)
    const requests = calls.filter(({ url }) => !url.pathname.endsWith('/csrf'))
    assert.ok(requests.every(({ url, options }) => url.searchParams.get('workspace_id') === '7' && options.credentials === 'include'))
    assert.equal(requests[0].url.searchParams.get('supplier_id'), '3')
    assert.equal(requests[0].url.searchParams.get('level'), 'unknown')
    assert.equal(requests[1].url.pathname, '/api/v1/risks/5')
    assert.equal(requests[2].url.pathname, '/api/v1/risks/assess')
    assert.equal(requests[2].options.headers['X-CSRF-Token'], token)
    assert.deepEqual(JSON.parse(requests[2].options.body), { supplier_id: 3 })
    await assert.rejects(assessRisk(7, 0))
    await assert.rejects(listRisks(null))
  } finally { setCsrfToken(null); globalThis.fetch = original }
})

test('invalid responses, permissions, workspace isolation and expiry are handled', async () => {
  const original = globalThis.fetch
  const originalWindow = globalThis.window
  const events = []
  globalThis.window = { dispatchEvent: (event) => events.push(event.type) }
  try {
    globalThis.fetch = async () => json({})
    await assert.rejects(listRisks(1), /Invalid risk list/)
    await assert.rejects(getRisk(1, 2), /Invalid risk detail/)
    globalThis.fetch = async () => json({ detail: 'Not found' }, 404)
    await assert.rejects(getRisk(2, 3), (error) => /workspace/.test(riskError(error)))
    assert.match(riskError({ status: 403 }), /role/)
    globalThis.fetch = async () => json({ detail: 'Authentication required' }, 401)
    await assert.rejects(listRisks(1), (error) => error.status === 401)
    assert.deepEqual(events, ['procureai:session-expired'])
  } finally {
    globalThis.fetch = original
    if (originalWindow === undefined) delete globalThis.window
    else globalThis.window = originalWindow
  }
})

test('risk view shows rules and permissions, with loading, empty and unknown states', async () => {
  const server = await createServer({ configFile: false, appType: 'custom',
    optimizeDeps: { noDiscovery: true, include: [] }, server: { middlewareMode: true, watch: null, ws: false } })
  try {
    const { RiskPage, RiskRegister } = await server.ssrLoadModule('/src/risks/RiskPage.jsx')
    const render = (component, props) => renderToStaticMarkup(React.createElement(component, props))
    assert.match(render(RiskPage, { workspaceId: 1, canAssess: true }), /Run assessment/)
    const viewer = render(RiskPage, { workspaceId: 1, canAssess: false })
    assert.doesNotMatch(viewer, /Run assessment/)
    assert.match(viewer, /15–30/)
    assert.match(viewer, /Fewer than 3/)
    assert.match(viewer, /Quotation validity/)
    assert.match(render(RiskRegister, { part: { loading: true } }), /Loading risk/)
    assert.match(render(RiskRegister, { part: { error: 'Failed' } }), /Try again/)
    assert.match(render(RiskRegister, { part: { data: { items: [], total: 0, offset: 0, limit: 20 } } }), /No assessments/)
    const html = render(RiskRegister, { part: { data: { items: [assessment], total: 1, offset: 0, limit: 20 } } })
    assert.match(html, /Unknown/)
    assert.match(html, /Insufficient information/)
  } finally { await server.close() }
})
