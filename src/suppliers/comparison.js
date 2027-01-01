import { api, ApiError } from '../api/client.js'

export const comparisonSorts = ['score', 'price', 'lead_time', 'performance', 'name']
export const comparisonRisks = ['low', 'medium', 'high', 'unknown']
export const priceReasons = {
  reference_quotation_required: 'Select a reference quotation to compare prices.',
  no_eligible_quotation: 'No eligible quotation is stored for this supplier.',
  currency_mismatch: 'Currency differs from the reference quotation.',
  items_or_quantities_or_units_mismatch: 'Items, quantities or units differ from the reference quotation.',
}

function scope(workspaceId, params) {
  if (!Number.isSafeInteger(workspaceId) || workspaceId <= 0) throw new ApiError('Select a workspace first.', 400)
  return { workspaceId, params }
}

export async function listComparisons(workspaceId, filters = {}, signal) {
  const { quotationId, q, category, status, risk, sort = 'score', offset = 0, limit = 20 } = filters
  const page = await api.get('/api/v1/suppliers/comparison', { ...scope(workspaceId, {
    quotation_id: quotationId || undefined, q: q?.trim() || undefined, category: category?.trim() || undefined,
    status: status || undefined, risk: risk || undefined, sort, offset, limit,
  }), signal })
  if (!Array.isArray(page?.items) || !page.method?.weights || !Number.isSafeInteger(page.total) ||
    !Number.isSafeInteger(page.offset) || !Number.isSafeInteger(page.limit) || page.limit <= 0) {
    throw new ApiError('Invalid comparison response.', 502)
  }
  return page
}

export async function getComparison(workspaceId, id, quotationId, signal) {
  if (!Number.isSafeInteger(id) || id <= 0) throw new ApiError('Invalid supplier ID.', 400)
  const result = await api.get(`/api/v1/suppliers/${id}/comparison`, {
    ...scope(workspaceId, { quotation_id: quotationId || undefined }), signal,
  })
  if (!result?.supplier || !result.method?.weights) throw new ApiError('Invalid comparison detail response.', 502)
  return result
}

export function comparisonError(error) {
  if (error?.status === 0) return 'Cannot reach the backend. Check the connection and try again.'
  if (error?.status === 403 || error?.status === 404) return 'The workspace, supplier or reference quotation is unavailable.'
  if ([400, 422].includes(error?.status)) return error.message || 'Check the comparison filters.'
  return 'Unable to load supplier comparisons. Please try again.'
}

export function priceExplanation(reason) {
  return priceReasons[reason] || (reason ? 'A comparable price is unavailable.' : 'No price information available.')
}
