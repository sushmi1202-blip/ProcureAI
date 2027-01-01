// Session cookies stay in the browser. The CSRF token is kept in memory only.
const configuredBase = import.meta.env?.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
const base = new URL(configuredBase)
if (!['http:', 'https:'].includes(base.protocol) || base.username || base.password || base.search || base.hash || base.pathname !== '/') {
  throw new Error('VITE_API_BASE_URL must be an HTTP(S) origin without credentials, a path, or query parameters.')
}

let csrfToken = null
let csrfRequest = null

export class ApiError extends Error {
  constructor(message, status = 0, details = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.details = details
  }
}

export function setCsrfToken(token) {
  csrfToken = typeof token === 'string' && token.length ? token : null
}

function buildUrl(path, { workspaceId, params = {} } = {}) {
  if (typeof path !== 'string' || !path.startsWith('/') || path.startsWith('//') || path.includes('\\')) {
    throw new ApiError('Use an API path beginning with a single slash.')
  }
  const url = new URL(path, base)
  if (url.origin !== base.origin || url.hash) throw new ApiError('Invalid API path.')
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null) url.searchParams.set(key, String(value))
  }
  if (workspaceId !== undefined && workspaceId !== null) {
    if (!Number.isSafeInteger(workspaceId) || workspaceId <= 0) throw new ApiError('Invalid workspace ID.')
    if (url.searchParams.has('workspace_id') && url.searchParams.get('workspace_id') !== String(workspaceId)) {
      throw new ApiError('Conflicting workspace IDs.')
    }
    url.searchParams.set('workspace_id', String(workspaceId))
  }
  return url
}

async function send(url, { method, headers, body, signal }) {
  let response
  try {
    response = await fetch(url, { method, headers, body, signal, credentials: 'include', redirect: 'error' })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new ApiError('Cannot reach the API. Check the backend URL, server and CORS settings.')
  }
  let data = null
  if (response.status !== 204 && response.status !== 205) {
    const contentType = response.headers.get('content-type') || ''
    if (contentType.includes('application/json')) {
      try { data = await response.json() } catch { throw new ApiError('The API returned invalid JSON.', response.status) }
    } else if (response.ok) {
      throw new ApiError('The API returned an unexpected response format.', response.status)
    }
  }
  if (!response.ok) {
    if (response.status === 401 || response.status === 403) setCsrfToken(null)
    if (response.status === 401 && url.pathname !== '/api/v1/auth/login' && typeof window !== 'undefined') {
      window.dispatchEvent(new Event('procureai:session-expired'))
    }
    const message = typeof data?.detail === 'string' ? data.detail : `API request failed (${response.status}).`
    throw new ApiError(message, response.status, Array.isArray(data?.detail)
      ? data.detail.map(({ loc, msg, type }) => ({ loc, msg, type })) : null)
  }
  return data
}

async function getCsrfToken() {
  if (csrfToken) return csrfToken
  if (!csrfRequest) {
    csrfRequest = send(buildUrl('/api/v1/auth/csrf'), { method: 'GET', headers: { Accept: 'application/json' } })
      .then((data) => {
        if (!data?.csrf_token) throw new ApiError('The API did not return a CSRF token.')
        setCsrfToken(data.csrf_token)
        return csrfToken
      }).finally(() => { csrfRequest = null })
  }
  return csrfRequest
}

export async function request(method, path, { body, workspaceId, params, signal } = {}) {
  method = method.toUpperCase()
  if (!['GET', 'POST', 'PATCH', 'DELETE'].includes(method)) throw new ApiError('Unsupported HTTP method.')
  const url = buildUrl(path, { workspaceId, params })
  const headers = { Accept: 'application/json' }
  const isWrite = method !== 'GET'
  const isLogin = method === 'POST' && url.pathname === '/api/v1/auth/login'
  if (isWrite && !isLogin) headers['X-CSRF-Token'] = await getCsrfToken()
  if (!isWrite && body !== undefined) throw new ApiError('GET requests cannot have a body.')
  let payload
  if (body !== undefined) {
    if (typeof FormData !== 'undefined' && body instanceof FormData) payload = body
    else {
      headers['Content-Type'] = 'application/json'
      payload = JSON.stringify(body)
    }
  }
  const data = await send(url, { method, headers, body: payload, signal })
  if (method === 'POST' && url.pathname === '/api/v1/auth/logout') setCsrfToken(null)
  return data
}

export const api = {
  get: (path, options) => request('GET', path, options),
  post: (path, body, options) => request('POST', path, { ...options, body }),
  patch: (path, body, options) => request('PATCH', path, { ...options, body }),
  delete: (path, options) => request('DELETE', path, options),
}
