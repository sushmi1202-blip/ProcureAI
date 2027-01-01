import { api, ApiError } from '../api/client.js'

export const currencies = ['USD', 'EUR', 'GBP', 'INR', 'CAD', 'AUD']
export const transitions = {
  draft: ['received'], received: ['under_review'], under_review: ['accepted', 'rejected'], accepted: [], rejected: [],
}

function scope(workspaceId, params) {
  if (!Number.isSafeInteger(workspaceId) || workspaceId <= 0) throw new ApiError('Select a workspace first.', 400)
  return { workspaceId, params }
}
function path(id) {
  if (!Number.isSafeInteger(id) || id <= 0) throw new ApiError('Invalid quotation ID.', 400)
  return `/api/v1/quotations/${id}`
}
export async function listQuotations(workspaceId, offset = 0, limit = 20, signal) {
  const result = await api.get('/api/v1/quotations', { ...scope(workspaceId, { offset, limit }), signal })
  if (!Array.isArray(result?.items) || !Number.isSafeInteger(result.total) ||
    !Number.isSafeInteger(result.offset) || !Number.isSafeInteger(result.limit) || result.limit <= 0) {
    throw new ApiError('Invalid quotation list response.', 502)
  }
  return result
}
export async function getQuotation(workspaceId, id, signal) {
  const result = await api.get(path(id), { ...scope(workspaceId), signal })
  if (!Array.isArray(result?.items)) throw new ApiError('Invalid quotation detail response.', 502)
  return result
}
export async function createQuotation(workspaceId, payload) {
  return api.post('/api/v1/quotations', payload, scope(workspaceId))
}
export async function updateQuotation(workspaceId, id, payload) {
  return api.patch(path(id), payload, scope(workspaceId))
}
export async function changeQuotationStatus(workspaceId, id, status) {
  return api.post(`${path(id)}/status`, { status }, scope(workspaceId))
}

// All supported currencies use two minor-unit digits. Never parse prices as floats.
export function priceToMinor(value) {
  const text = String(value).trim()
  if (!/^\d+(\.\d{1,2})?$/.test(text)) throw new Error('Enter a price with up to two decimal places.')
  const [whole, fraction = ''] = text.split('.')
  const minor = BigInt(whole) * 100n + BigInt(fraction.padEnd(2, '0'))
  if (minor > 1000000000000n) throw new Error('Unit price exceeds the supported limit.')
  return Number(minor)
}
export function minorToPrice(value) {
  if (!Number.isSafeInteger(value) || value < 0) return ''
  const minor = BigInt(value)
  return `${minor / 100n}.${String(minor % 100n).padStart(2, '0')}`
}
export function formatMoney(value, currency) {
  if (!Number.isSafeInteger(value) || value < 0 || !currencies.includes(currency)) return 'Unavailable'
  const minor = BigInt(value)
  const formatter = new Intl.NumberFormat('en-US', { style: 'currency', currency, currencyDisplay: 'code', minimumFractionDigits: 2, maximumFractionDigits: 2 })
  return formatter.formatToParts(minor / 100n).map((part) => part.type === 'fraction' ? String(minor % 100n).padStart(2, '0') : part.value).join('')
}
export function quotePayload(fields, editing = false) {
  const reference = fields.reference.trim()
  if (!reference || reference.length > 40) throw new Error('Enter a reference of up to 40 characters.')
  if (!currencies.includes(fields.currency)) throw new Error('Select a supported currency.')
  if (!fields.date || (fields.valid_until && fields.valid_until < fields.date)) throw new Error('Validity must be on or after the quotation date.')
  if (!editing && (!Number.isSafeInteger(fields.supplier_id) || fields.supplier_id <= 0)) throw new Error('Select an active supplier.')
  if (!fields.items.length || fields.items.length > 500) throw new Error('Add between 1 and 500 line items.')
  const items = fields.items.map((line, index) => {
    const description = line.description.trim(), unit = line.unit.trim(), quantity = String(line.quantity).trim()
    if (!description || description.length > 200 || !unit || unit.length > 30) throw new Error(`Check description and unit on line ${index + 1}.`)
    if (!/^\d{1,8}(\.\d{1,4})?$/.test(quantity) || BigInt(quantity.replace('.', '')) === 0n) {
      throw new Error(`Enter a positive quantity with up to four decimal places on line ${index + 1}.`)
    }
    let price
    try { price = priceToMinor(line.price) } catch (error) { throw new Error(`Line ${index + 1}: ${error.message}`) }
    return { description, unit, quantity, unit_price_minor: price, bom_item_id: line.bom_item_id ?? null }
  })
  const links = items.map((item) => item.bom_item_id).filter((id) => id !== null)
  if (new Set(links).size !== links.length) throw new Error('A BOM item can only be linked once.')
  return { reference, currency: fields.currency, date: fields.date, valid_until: fields.valid_until || null, items,
    ...(!editing ? { supplier_id: fields.supplier_id, bom_id: fields.bom_id || null } : {}) }
}
export function quoteError(error) {
  if (error?.status === 0) return 'Cannot reach the backend. Check the connection and try again.'
  if (error?.status === 403) return 'Your role cannot perform this action, or the security check failed.'
  if (error?.status === 404) return 'The quotation or a referenced record was not found in this workspace.'
  if (error?.status === 409) return error.message || 'The quotation conflicts with an existing record.'
  if (error?.status === 422 && Array.isArray(error.details) && error.details.length) {
    return error.details.slice(0, 3).map(({ loc, msg }) =>
      `${(loc || []).filter((part) => part !== 'body').join('.') || 'Field'}: ${msg}`).join(' · ')
  }
  if ([400, 422].includes(error?.status)) return error.message || 'Check the quotation fields.'
  return 'Unable to complete the quotation request. Please try again.'
}
