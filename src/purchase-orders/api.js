import { api, ApiError } from '../api/client.js'
import { listQuotations } from '../quotations/api.js'

export const nextStatuses = {
  draft: ['pending_approval', 'cancelled'],
  pending_approval: ['approved', 'cancelled'],
  approved: ['ordered', 'cancelled'],
  ordered: ['partially_received', 'received', 'cancelled'],
  partially_received: ['received'], received: [], cancelled: [],
}

export function availableStatuses(status, canApprove) {
  return (nextStatuses[status] || []).filter((next) =>
    canApprove || !(next === 'approved' || (next === 'cancelled' && ['approved', 'ordered'].includes(status))))
}

function scope(workspaceId, params) {
  if (!Number.isSafeInteger(workspaceId) || workspaceId <= 0) throw new ApiError('Select a workspace first.', 400)
  return { workspaceId, params }
}
function path(id) {
  if (!Number.isSafeInteger(id) || id <= 0) throw new ApiError('Invalid purchase order ID.', 400)
  return `/api/v1/purchase-orders/${id}`
}
export async function listOrders(workspaceId, offset = 0, limit = 20, signal) {
  const page = await api.get('/api/v1/purchase-orders', { ...scope(workspaceId, { offset, limit }), signal })
  if (!Array.isArray(page?.items) || !Number.isSafeInteger(page.total) || !Number.isSafeInteger(page.offset) ||
    !Number.isSafeInteger(page.limit) || page.limit <= 0) throw new ApiError('Invalid order list response.', 502)
  return page
}
export async function getOrder(workspaceId, id, signal) {
  const order = await api.get(path(id), { ...scope(workspaceId), signal })
  if (!Array.isArray(order?.items)) throw new ApiError('Invalid order detail response.', 502)
  return order
}
export async function createOrder(workspaceId, quotationId, date) {
  if (!Number.isSafeInteger(quotationId) || quotationId <= 0) throw new ApiError('Select an accepted quotation.', 400)
  return api.post('/api/v1/purchase-orders', { quotation_id: quotationId, ...(date ? { date } : {}) }, scope(workspaceId))
}
export async function updateOrderDate(workspaceId, id, date) {
  if (!date) throw new ApiError('Enter an order date.', 400)
  return api.patch(path(id), { date }, scope(workspaceId))
}
export async function changeOrderStatus(workspaceId, id, status) {
  return api.post(`${path(id)}/status`, { status }, scope(workspaceId))
}

// The list endpoints have no status/availability filters. Check both paginated
// lists for the picker; the server also rejects duplicate or unaccepted quotes.
export async function eligibleQuotations(workspaceId, signal) {
  async function all(fetchPage) {
    const rows = []
    let offset = 0
    while (true) {
      const page = await fetchPage(workspaceId, offset, 100, signal)
      if (page.offset !== offset || (!page.items.length && offset < page.total)) {
        throw new ApiError('Pagination did not advance.', 502)
      }
      rows.push(...page.items)
      if (!page.items.length || page.offset + page.items.length >= page.total) return rows
      const next = page.offset + page.items.length
      if (next <= offset) throw new ApiError('Pagination did not advance.', 502)
      offset = next
    }
  }
  const [orders, quotes] = await Promise.all([all(listOrders), all(listQuotations)])
  const used = new Set(orders.map((order) => order.quotation_id))
  return quotes.filter((quote) => quote.status === 'accepted' && !used.has(quote.id))
}

export function orderError(error) {
  if (error?.status === 0) return 'Cannot reach the backend. Check the connection and try again.'
  if (error?.status === 403) return 'Your role cannot perform this action, or the security check failed.'
  if (error?.status === 404) return 'The order or quotation was not found in this workspace.'
  if (error?.status === 409) return error.message || 'The order changed or already exists. Refresh and try again.'
  if ([400, 422].includes(error?.status)) return error.message || 'Check the order information.'
  return 'Unable to complete the purchase order request. Please try again.'
}
