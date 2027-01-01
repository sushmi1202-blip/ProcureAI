import { test } from 'node:test'
import assert from 'node:assert/strict'
import { randomBytes } from 'node:crypto'
import { api, setCsrfToken } from '../../src/api/client.js'
import {
  currentUser, hasPermission, login, loginErrorMessage, logout, selectMembership, validateLogin, workspaceAccess,
} from '../../src/auth/session.js'

const secret = () => randomBytes(24).toString('hex')
const json = (data, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
})
const memberships = [
  { workspace_id: 4, role: 'admin', permissions: ['workspace:manage'] },
  { workspace_id: 8, role: 'buyer', permissions: ['procurement:write'] },
  { workspace_id: 9, role: 'viewer', permissions: ['procurement:read'] },
]
const user = { id: 1, name: 'Demo User', memberships }

test('validates missing and malformed credentials without sending requests', async () => {
  const original = globalThis.fetch
  let calls = 0
  globalThis.fetch = async () => { calls++; return json({}) }
  try {
    assert.ok(validateLogin('', ''))
    assert.ok(validateLogin('invalid', secret()))
    await assert.rejects(login('', ''), (e) => e.status === 422)
    assert.equal(calls, 0)
  } finally { globalThis.fetch = original }
})

test('login, current user and logout use cookie credentials and CSRF', async () => {
  const original = globalThis.fetch
  const token = secret()
  const password = secret()
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ path: url.pathname, options })
    if (url.pathname.endsWith('/login')) return json({ user, csrf_token: token })
    if (url.pathname.endsWith('/me')) return json(user)
    if (url.pathname.endsWith('/logout')) return new Response(null, { status: 204 })
    throw Error('Unexpected request')
  }
  try {
    setCsrfToken(null)
    assert.deepEqual(await login(' demo@example.test ', password), user)
    assert.deepEqual(await currentUser(), user)
    await logout()
    assert.equal(JSON.parse(calls[0].options.body).email, 'demo@example.test')
    assert.equal(JSON.parse(calls[0].options.body).password, password)
    assert.ok(calls.every(({ options }) => options.credentials === 'include'))
    assert.equal(calls[2].options.headers['X-CSRF-Token'], token)
    assert.equal(calls.length, 3)
  } finally { setCsrfToken(null); globalThis.fetch = original }
})

test('incorrect credentials and expired sessions are handled without replay', async () => {
  const original = globalThis.fetch
  const originalWindow = globalThis.window
  const events = []
  globalThis.window = { dispatchEvent: (event) => events.push(event.type) }
  let calls = 0
  globalThis.fetch = async () => { calls++; return json({ detail: 'Authentication required' }, 401) }
  try {
    await assert.rejects(login('demo@example.test', secret()), (e) => {
      assert.match(loginErrorMessage(e), /incorrect/)
      return e.status === 401
    })
    assert.deepEqual(events, [])
    assert.equal(await currentUser(), null)
    assert.deepEqual(events, ['procureai:session-expired'])
    await logout()
    assert.equal(calls, 3)
  } finally {
    setCsrfToken(null)
    globalThis.fetch = original
    if (originalWindow === undefined) delete globalThis.window
    else globalThis.window = originalWindow
  }
})

test('roles and workspace selection use server memberships and permissions', () => {
  assert.equal(selectMembership(user, 8).role, 'buyer')
  assert.equal(selectMembership(user, 999).workspace_id, 4)
  assert.equal(selectMembership(null, 4), null)
  assert.equal(hasPermission(memberships[0], 'workspace:manage'), true)
  assert.equal(hasPermission(memberships[1], 'workspace:manage'), false)
  assert.equal(hasPermission(memberships[2], 'procurement:write'), false)
  assert.equal(hasPermission(null, 'workspace:manage'), false)
})

test('restored sessions fetch CSRF before a write and keep workspace selection in requests', async () => {
  const original = globalThis.fetch
  const token = secret()
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options })
    return url.pathname.endsWith('/csrf') ? json({ csrf_token: token }) : json({ ok: true })
  }
  try {
    setCsrfToken(null)
    await api.patch('/api/v1/example', {}, { workspaceId: selectMembership(user, 8).workspace_id })
    assert.equal(calls[0].url.pathname, '/api/v1/auth/csrf')
    assert.equal(calls[1].url.searchParams.get('workspace_id'), '8')
    assert.equal(calls[1].options.headers['X-CSRF-Token'], token)
  } finally { setCsrfToken(null); globalThis.fetch = original }
})

test('workspace access is checked with the selected server membership', async () => {
  const original = globalThis.fetch
  let path
  globalThis.fetch = async (url) => {
    path = url.pathname
    return json({ workspace_id: 8, role: 'buyer', permissions: ['procurement:write'] })
  }
  try {
    const access = await workspaceAccess(selectMembership(user, 8).workspace_id)
    assert.equal(path, '/api/v1/auth/workspaces/8/access')
    assert.equal(access.role, 'buyer')
    await assert.rejects(workspaceAccess(4), /Unexpected workspace/)
    await assert.rejects(workspaceAccess(-1), /Invalid workspace/)
  } finally { globalThis.fetch = original }
})
