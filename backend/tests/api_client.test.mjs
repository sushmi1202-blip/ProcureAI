import { test } from 'node:test'
import assert from 'node:assert/strict'
import { api, ApiError, setCsrfToken } from '../../src/api/client.js'

function json(data, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } })
}

test('requests include cookies, workspace parameters and JSON', async () => {
  const original = globalThis.fetch
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options })
    return url.pathname === '/api/v1/auth/csrf' ? json({ csrf_token: 'test-token' }) : json({ id: 4 })
  }
  try {
    setCsrfToken(null)
    assert.deepEqual(await api.patch('/api/v1/suppliers/4', { name: 'Demo' }, { workspaceId: 2 }), { id: 4 })
    assert.equal(calls.length, 2)
    assert.equal(calls[1].url.searchParams.get('workspace_id'), '2')
    assert.equal(calls[1].options.credentials, 'include')
    assert.equal(calls[1].options.headers['X-CSRF-Token'], 'test-token')
    assert.equal(calls[1].options.body, '{"name":"Demo"}')
    await api.get('/health')
    assert.equal(calls[2].options.method, 'GET')
    await api.delete('/api/v1/example', { workspaceId: 2 })
    assert.equal(calls[3].options.method, 'DELETE')
  } finally {
    setCsrfToken(null)
    globalThis.fetch = original
  }
})

test('login skips CSRF lookup and errors do not replay writes', async () => {
  const original = globalThis.fetch
  let calls = 0
  globalThis.fetch = async () => { calls++; return json({ detail: 'Forbidden' }, 403) }
  try {
    setCsrfToken('test-token')
    await assert.rejects(api.post('/api/v1/auth/login', {}), (e) => e instanceof ApiError && e.status === 403)
    assert.equal(calls, 1)
    setCsrfToken('test-token')
    await assert.rejects(api.post('/api/v1/suppliers', {}, { workspaceId: 2 }), (e) => e.status === 403)
    assert.equal(calls, 2)
  } finally {
    setCsrfToken(null)
    globalThis.fetch = original
  }
})

test('rejects foreign paths and reports network errors', async () => {
  const original = globalThis.fetch
  globalThis.fetch = async () => { throw new TypeError('offline') }
  try {
    await assert.rejects(api.get('//untrusted.example'), ApiError)
    await assert.rejects(api.get('/health', { workspaceId: -1 }), ApiError)
    await assert.rejects(api.get('/health'), (e) => e instanceof ApiError && e.status === 0)
  } finally {
    globalThis.fetch = original
  }
})
