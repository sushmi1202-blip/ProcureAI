import { api, ApiError } from '../api/client.js'

function scope(workspaceId, params) {
  if (!Number.isSafeInteger(workspaceId) || workspaceId <= 0) throw new ApiError('Select a workspace first.')
  return { workspaceId, params }
}

function supplierPath(id) {
  if (!Number.isSafeInteger(id) || id <= 0) throw new ApiError('Invalid supplier ID.')
  return `/api/v1/suppliers/${id}`
}

export async function listSuppliers(workspaceId, { q, category, status, offset = 0, limit = 20 } = {}, signal) {
  const page = await api.get('/api/v1/suppliers', { ...scope(workspaceId, {
    q: q?.trim() || undefined, category: category?.trim() || undefined, status: status || undefined, offset, limit,
  }), signal })
  if (!Array.isArray(page?.items) || !Number.isSafeInteger(page.total) || !Number.isSafeInteger(page.offset) ||
    !Number.isSafeInteger(page.limit) || page.limit <= 0) throw new ApiError('Invalid supplier page.', 502)
  return page
}

export async function getSupplier(workspaceId, id, signal) {
  return api.get(supplierPath(id), { ...scope(workspaceId), signal })
}

export function createSupplier(workspaceId, payload) {
  return api.post('/api/v1/suppliers', payload, scope(workspaceId))
}

export function updateSupplier(workspaceId, id, payload) {
  return api.patch(supplierPath(id), payload, scope(workspaceId))
}

export function supplierError(error) {
  if (error?.status === 0) return 'Cannot reach the backend. Check that it is running and try again.'
  if (error?.status === 403) return 'Your role does not allow this action. Please check your workspace access.'
  if (error?.status === 404) return 'This supplier or workspace could not be found.'
  if (error?.status === 409) return 'A supplier with that name already exists, or the record conflicts with another change.'
  if (error?.status === 422) return 'Check the supplier fields and try again.'
  return 'Unable to complete the supplier request. Please try again.'
}

export function supplierPayload(fields) {
  const name = fields.name.trim()
  const category = fields.category.trim()
  if (!name || name.length > 160 || !category || category.length > 120) throw new Error('Enter a name and category within the allowed lengths.')
  function optionalInteger(value, max, label) {
    if (value === '' || value == null) return null
    if (!/^\d+$/.test(String(value)) || Number(value) > max) throw new Error(`${label} must be a whole number from 0 to ${max}.`)
    return Number(value)
  }
  return { name, category, lead_days: optionalInteger(fields.lead_days, 3650, 'Lead time'),
    score: optionalInteger(fields.score, 100, 'Performance score') }
}
