import { test } from 'node:test'
import assert from 'node:assert/strict'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { comparisonError, getComparison, listComparisons, priceExplanation } from '../../src/suppliers/comparison.js'

const json = (data, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
})
const method = { weights: { price: 40, lead_time: 25, performance: 25, risk: 10 }, explanation: 'Stored scoring rules.' }
const supplier = { supplier_id: 3, name: 'Demo Atlas', category: 'Parts', status: 'active',
  lead_days: null, performance_score: 80, risk_level: null, historical_spend_minor: { USD: 1200, EUR: 300 },
  price: null, price_unavailable_reason: 'currency_mismatch', overall_score: '80.00', coverage_percent: 25,
  components: { performance: { weight: 25, score: '80.00' } } }

test('comparison list and detail forward the workspace, anchor and supported filters', async () => {
  const original = globalThis.fetch
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options })
    return url.pathname.endsWith('/suppliers/comparison')
      ? json({ items: [supplier], total: 1, offset: 20, limit: 20, method, anchor_quotation_id: 9 })
      : json({ supplier, method, anchor_quotation_id: 9 })
  }
  try {
    const page = await listComparisons(7, { quotationId: 9, q: ' Atlas ', category: 'Parts', status: 'active',
      risk: 'high', sort: 'price', offset: 20, limit: 20 })
    const detail = await getComparison(7, 3, 9)
    assert.equal(page.items[0].overall_score, '80.00')
    assert.deepEqual(detail.supplier.historical_spend_minor, { USD: 1200, EUR: 300 })
    for (const { url, options } of calls) {
      assert.equal(url.searchParams.get('workspace_id'), '7')
      assert.equal(url.searchParams.get('quotation_id'), '9')
      assert.equal(options.credentials, 'include')
    }
    for (const [key, value] of Object.entries({ q: 'Atlas', category: 'Parts', status: 'active', risk: 'high', sort: 'price', offset: '20', limit: '20' })) {
      assert.equal(calls[0].url.searchParams.get(key), value)
    }
    assert.equal(calls[1].url.pathname, '/api/v1/suppliers/3/comparison')
    await assert.rejects(listComparisons(null))
    await assert.rejects(getComparison(7, -1))
  } finally { globalThis.fetch = original }
})

test('missing data and access failures remain explicit', async () => {
  const original = globalThis.fetch
  const originalWindow = globalThis.window
  const events = []
  globalThis.window = { dispatchEvent: (event) => events.push(event.type) }
  try {
    assert.match(priceExplanation('currency_mismatch'), /Currency/)
    assert.match(priceExplanation('items_or_quantities_or_units_mismatch'), /Items, quantities or units/)
    assert.match(priceExplanation('reference_quotation_required'), /reference/)
    globalThis.fetch = async () => json({})
    await assert.rejects(listComparisons(1), /Invalid comparison/)
    await assert.rejects(getComparison(1, 1), /Invalid comparison/)
    globalThis.fetch = async () => json({ detail: 'Workspace not found' }, 404)
    await assert.rejects(getComparison(1, 2), (e) => /unavailable/.test(comparisonError(e)))
    globalThis.fetch = async () => json({ detail: 'Authentication required' }, 401)
    await assert.rejects(listComparisons(1), (e) => e.status === 401)
    assert.deepEqual(events, ['procureai:session-expired'])
  } finally {
    globalThis.fetch = original
    if (originalWindow === undefined) delete globalThis.window
    else globalThis.window = originalWindow
  }
})

test('comparison view displays backend scores, coverage and incomparable prices', async () => {
  const server = await createServer({ configFile: false, appType: 'custom',
    optimizeDeps: { noDiscovery: true, include: [] }, server: { middlewareMode: true, watch: null, ws: false } })
  try {
    const { ComparisonRegister, SupplierComparisonPage } = await server.ssrLoadModule('/src/suppliers/SupplierComparisonPage.jsx')
    const render = (component, props) => renderToStaticMarkup(React.createElement(component, props))
    assert.match(render(SupplierComparisonPage, { workspaceId: 1 }), /Supplier comparison/)
    assert.match(render(ComparisonRegister, { part: { loading: true } }), /Loading supplier comparisons/)
    assert.match(render(ComparisonRegister, { part: { error: 'Failed' } }), /Try again/)
    assert.match(render(ComparisonRegister, { part: { data: { items: [], total: 0, offset: 0, limit: 20 } } }), /No suppliers/)
    const html = render(ComparisonRegister, { part: { data: { items: [supplier], total: 1, offset: 0, limit: 20 } }, sort: 'score' })
    assert.match(html, /80.00/)
    assert.match(html, /25%/)
    assert.match(html, /Currency differs/)
    assert.match(html, /No assessment/)
  } finally { await server.close() }
})
