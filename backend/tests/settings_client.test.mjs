import { test } from 'node:test'
import assert from 'node:assert/strict'
import { randomBytes } from 'node:crypto'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'
import { setCsrfToken } from '../../src/api/client.js'
import { getProfile, getWorkspace, updateProfile, updateWorkspace, validateName, settingsError } from '../../src/settings/api.js'

const json = (data, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
})

test('profile and workspace reads and writes use cookies and CSRF', async () => {
  const original = globalThis.fetch
  const token = randomBytes(24).toString('hex')
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options })
    if (url.pathname.endsWith('/csrf')) return json({ csrf_token: token })
    return url.pathname.endsWith('/profile') ? json({ id: 1, name: 'Demo', email: 'demo@example.test' }) :
      json({ id: 7, name: 'Demo workspace', role: 'admin' })
  }
  try {
    setCsrfToken(null)
    assert.equal((await getProfile()).email, 'demo@example.test')
    assert.equal((await getWorkspace(7)).role, 'admin')
    await updateProfile(' Updated ')
    await updateWorkspace(7, ' New workspace ')
    const requests = calls.filter(({ url }) => !url.pathname.endsWith('/csrf'))
    assert.deepEqual(requests.map(({ options }) => options.method), ['GET', 'GET', 'PATCH', 'PATCH'])
    assert.ok(requests.every(({ options }) => options.credentials === 'include'))
    assert.equal(requests[0].url.searchParams.has('workspace_id'), false)
    assert.equal(requests[1].url.searchParams.get('workspace_id'), '7')
    assert.equal(requests[3].url.searchParams.get('workspace_id'), '7')
    assert.ok(requests.slice(2).every(({ options }) => options.headers['X-CSRF-Token'] === token))
    assert.deepEqual(JSON.parse(requests[2].options.body), { name: 'Updated' })
    assert.deepEqual(JSON.parse(requests[3].options.body), { name: 'New workspace' })
  } finally { setCsrfToken(null); globalThis.fetch = original }
})

test('validation, workspace mismatch and permission errors are explicit', async () => {
  assert.throws(() => validateName(' ', 120))
  assert.throws(() => validateName('x'.repeat(161), 160))
  assert.match(settingsError({ status: 403 }), /role/)
  const original = globalThis.fetch
  const originalWindow = globalThis.window
  const events = []
  globalThis.window = { dispatchEvent: (event) => events.push(event.type) }
  try {
    globalThis.fetch = async () => json({ id: 8, name: 'Other' })
    await assert.rejects(getWorkspace(7), /Invalid workspace/)
    await assert.rejects(getWorkspace(null), /No workspace/)
    await assert.rejects(updateProfile(' '), (error) => error.status === 422)
    globalThis.fetch = async () => json({ detail: 'Authentication required' }, 401)
    await assert.rejects(getProfile(), (error) => error.status === 401)
    assert.deepEqual(events, ['procureai:session-expired'])
  } finally {
    globalThis.fetch = original
    if (originalWindow === undefined) delete globalThis.window
    else globalThis.window = originalWindow
  }
})

test('settings fields keep email and non-admin workspace names read-only', async () => {
  const server = await createServer({ configFile: false, appType: 'custom',
    optimizeDeps: { noDiscovery: true, include: [] }, server: { middlewareMode: true, watch: null, ws: false } })
  try {
    const { SettingsFields, SettingsPage } = await server.ssrLoadModule('/src/settings/SettingsPage.jsx')
    const render = (component, props) => renderToStaticMarkup(React.createElement(component, props))
    const profile = render(SettingsFields, { workspace: false, data: { email: 'demo@example.test' }, name: 'Demo' })
    assert.match(profile, /type="email" readonly=""/i)
    for (const role of ['admin', 'buyer', 'viewer']) {
      const html = render(SettingsFields, { workspace: true, data: { id: 7, role }, name: 'Demo', canManage: role === 'admin' })
      assert.equal(/readonly=""/i.test(html), role !== 'admin')
    }
    assert.match(render(SettingsPage, { workspaceId: null }), /No workspace is selected/)
    assert.match(render(SettingsPage, { workspaceId: 7 }), /Loading workspace/)
  } finally { await server.close() }
})
