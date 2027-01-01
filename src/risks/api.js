import { api, ApiError } from '../api/client.js'

export const riskLevels = ['low', 'medium', 'high', 'unknown']
function scope(workspaceId, params) {
  if (!Number.isSafeInteger(workspaceId) || workspaceId <= 0) throw new ApiError('Select a workspace first.', 400)
  return { workspaceId, params }
}
function idPath(id) {
  if (!Number.isSafeInteger(id) || id <= 0) throw new ApiError('Select a valid assessment.', 400)
  return `/api/v1/risks/${id}`
}
export async function listRisks(workspaceId, { supplierId, level, offset = 0, limit = 20 } = {}, signal) {
  const page = await api.get('/api/v1/risks', { ...scope(workspaceId, {
    supplier_id: supplierId || undefined, level: level || undefined, offset, limit,
  }), signal })
  if (!Array.isArray(page?.items) || !Number.isSafeInteger(page.total) ||
    !Number.isSafeInteger(page.offset) || !Number.isSafeInteger(page.limit) || page.limit <= 0) {
    throw new ApiError('Invalid risk list response.', 502)
  }
  return page
}
export async function getRisk(workspaceId, id, signal) {
  const risk = await api.get(idPath(id), { ...scope(workspaceId), signal })
  if (!risk || !risk.level || !risk.supplier_id) throw new ApiError('Invalid risk detail response.', 502)
  return risk
}
export async function assessRisk(workspaceId, supplierId) {
  if (!Number.isSafeInteger(supplierId) || supplierId <= 0) throw new ApiError('Select a supplier first.', 400)
  return api.post('/api/v1/risks/assess', { supplier_id: supplierId }, scope(workspaceId))
}
export function riskError(error) {
  if (error?.status === 0) return 'Cannot reach the backend. Check the connection and try again.'
  if (error?.status === 403) return 'Your role cannot perform this action, or the security check failed.'
  if (error?.status === 404) return 'The supplier or assessment was not found in this workspace.'
  if ([400, 422].includes(error?.status)) return error.message || 'Check the selected supplier.'
  return 'Unable to complete the risk request. Please try again.'
}
