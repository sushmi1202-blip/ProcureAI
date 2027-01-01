import { api, ApiError } from '../api/client.js'

function options(workspaceId, signal) {
  if (!Number.isSafeInteger(workspaceId) || workspaceId <= 0) throw new ApiError('Select a workspace to view its dashboard.')
  return { workspaceId, signal }
}

export async function fetchDashboardSummary(workspaceId, signal) {
  const data = await api.get('/api/v1/dashboard/summary', options(workspaceId, signal))
  const fields = ['suppliers', 'boms', 'quotations_by_status', 'purchase_orders_by_status',
    'purchase_order_value_minor_by_currency', 'supplier_risks_by_level', 'procurement']
  if (!data || fields.some((key) => !data[key] || typeof data[key] !== 'object') ||
    !Array.isArray(data.recent_quotations) || !Array.isArray(data.recent_purchase_orders)) {
    throw new ApiError('The dashboard summary response is incomplete.')
  }
  return data
}

export async function fetchDashboardActivity(workspaceId, signal) {
  const data = await api.get('/api/v1/dashboard/activity', options(workspaceId, signal))
  if (!Array.isArray(data?.items)) throw new ApiError('The dashboard activity response is incomplete.')
  return data.items
}

export function dashboardError(error) {
  if (error?.status === 403 || error?.status === 404) return 'You do not have access to this workspace dashboard.'
  if (error?.status === 0) return 'Cannot reach the backend. Check that it is running and try again.'
  return 'Unable to load dashboard data. Please try again.'
}

export function formatMinor(amount, currency) {
  if (!Number.isSafeInteger(amount) || !currency) return 'Unavailable'
  try {
    // The backend currently accepts only currencies with two decimal places.
    const major = Math.trunc(amount / 100)
    const minor = Math.abs(amount % 100).toString().padStart(2, '0')
    const formatter = new Intl.NumberFormat('en-US', { style: 'currency', currency, currencyDisplay: 'code', minimumFractionDigits: 2, maximumFractionDigits: 2 })
    return formatter.formatToParts(major).map((part) => part.type === 'fraction' ? minor : part.value).join('')
  } catch { return 'Unavailable' }
}

export function statusLabel(value) {
  return String(value ?? '').replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
}
