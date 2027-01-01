import { api, ApiError, setCsrfToken } from '../api/client.js'

export function selectMembership(user, preferredId) {
  const memberships = Array.isArray(user?.memberships) ? user.memberships : []
  return memberships.find((entry) => entry.workspace_id === preferredId) || memberships[0] || null
}

export function hasPermission(membership, permission) {
  return Array.isArray(membership?.permissions) && membership.permissions.includes(permission)
}

export async function workspaceAccess(workspaceId) {
  if (!Number.isSafeInteger(workspaceId) || workspaceId <= 0) throw new ApiError('Invalid workspace ID.')
  const access = await api.get(`/api/v1/auth/workspaces/${workspaceId}/access`)
  if (access?.workspace_id !== workspaceId) throw new ApiError('Unexpected workspace response.')
  return access
}

export function validateLogin(email, password) {
  if (!email.trim() || !password) return 'Enter your email address and password.'
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) return 'Enter a valid email address.'
  return null
}

export async function login(email, password) {
  const error = validateLogin(email, password)
  if (error) throw new ApiError(error, 422)
  const result = await api.post('/api/v1/auth/login', { email: email.trim(), password })
  if (!result?.user || !result?.csrf_token) throw new ApiError('The server returned an incomplete login response.')
  setCsrfToken(result.csrf_token)
  return result.user
}

export async function currentUser() {
  try {
    return await api.get('/api/v1/auth/me')
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null
    throw error
  }
}

export async function logout() {
  try {
    await api.post('/api/v1/auth/logout')
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401) throw error
  }
  setCsrfToken(null)
}

export function loginErrorMessage(error) {
  if (error?.status === 401) return 'Email or password is incorrect.'
  if (error?.status === 429) return 'Too many login attempts. Please wait before trying again.'
  if (error?.status === 0) return 'Cannot reach the server. Check that the backend is running and try again.'
  if (error?.status === 422) return 'Check your email address and password and try again.'
  return 'Unable to sign in. Please try again.'
}
