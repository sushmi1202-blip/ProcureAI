import { api, ApiError } from '../api/client.js'

function scope(workspaceId) {
  if (!Number.isSafeInteger(workspaceId) || workspaceId <= 0) throw new ApiError('No workspace is selected.', 400)
  return { workspaceId }
}

export function validateName(value, max) {
  const name = typeof value === 'string' ? value.trim() : ''
  if (!name || name.length > max) throw new ApiError(`Enter a name between 1 and ${max} characters.`, 422)
  return name
}

export async function getProfile(signal) {
  const profile = await api.get('/api/v1/settings/profile', { signal })
  if (!profile?.id || typeof profile.name !== 'string' || typeof profile.email !== 'string') {
    throw new ApiError('Invalid profile response.', 502)
  }
  return profile
}
export async function updateProfile(name) {
  return api.patch('/api/v1/settings/profile', { name: validateName(name, 120) })
}
export async function getWorkspace(workspaceId, signal) {
  const workspace = await api.get('/api/v1/settings/workspace', { ...scope(workspaceId), signal })
  if (workspace?.id !== workspaceId || typeof workspace.name !== 'string') throw new ApiError('Invalid workspace response.', 502)
  return workspace
}
export async function updateWorkspace(workspaceId, name) {
  return api.patch('/api/v1/settings/workspace', { name: validateName(name, 160) }, scope(workspaceId))
}
export function settingsError(error) {
  if (error?.status === 0) return 'Cannot reach the backend. Check the connection and try again.'
  if (error?.status === 403) return 'Your role cannot perform this action, or the security check failed.'
  if (error?.status === 404) return 'This workspace is unavailable.'
  if ([400, 422].includes(error?.status)) return error.message || 'Check the name and try again.'
  return 'Unable to complete the settings request. Please try again.'
}
