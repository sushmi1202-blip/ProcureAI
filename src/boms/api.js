import { api, ApiError } from '../api/client.js'

export const MAX_BOM_BYTES = 5 * 1024 * 1024
const types = {
  csv: new Set(['text/csv', 'application/csv', 'text/plain', 'application/vnd.ms-excel', 'application/octet-stream']),
  xlsx: new Set(['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'application/octet-stream']),
}

export function validateBomFile(file) {
  if (!file) return 'Choose a CSV or XLSX file.'
  const extension = file.name?.split('.').at(-1)?.toLowerCase()
  if (!file.name?.includes('.') || !types[extension]) return 'Only CSV and XLSX files are supported.'
  if (file.type && !types[extension].has(file.type.split(';')[0].trim().toLowerCase())) return 'The file type does not match its extension.'
  if (!file.size) return 'The selected file is empty.'
  if (file.size > MAX_BOM_BYTES) return 'Choose a file no larger than 5 MB.'
  return null
}

function scope(workspaceId, params) {
  if (!Number.isSafeInteger(workspaceId) || workspaceId <= 0) throw new ApiError('Select a workspace first.', 400)
  return { workspaceId, params }
}

export async function previewBom(workspaceId, file) {
  const error = validateBomFile(file)
  if (error) throw new ApiError(error, 422)
  const options = scope(workspaceId)
  const form = new FormData()
  form.append('file', file)
  const result = await api.post('/api/v1/boms/preview', form, options)
  if (!Array.isArray(result?.rows) || !Array.isArray(result?.errors) || typeof result.valid !== 'boolean' ||
    (result.valid && !result.preview_token)) throw new ApiError('Invalid preview response.', 502)
  return result
}

export async function importBom(workspaceId, name, token) {
  const trimmed = name.trim()
  if (!trimmed || trimmed.length > 160 || !token) throw new ApiError('Enter a BOM name and preview the file first.', 422)
  return api.post('/api/v1/boms/import', { name: trimmed, preview_token: token }, scope(workspaceId))
}

export async function listBoms(workspaceId, offset = 0, limit = 20, signal) {
  const result = await api.get('/api/v1/boms', { ...scope(workspaceId, { offset, limit }), signal })
  if (!Array.isArray(result?.items) || !Number.isSafeInteger(result.total) ||
    !Number.isSafeInteger(result.offset) || !Number.isSafeInteger(result.limit) || result.limit <= 0) {
    throw new ApiError('Invalid BOM list response.', 502)
  }
  return result
}

export async function getBom(workspaceId, id, signal) {
  if (!Number.isSafeInteger(id) || id <= 0) throw new ApiError('Invalid BOM ID.')
  const result = await api.get(`/api/v1/boms/${id}`, { ...scope(workspaceId), signal })
  if (!Array.isArray(result?.items)) throw new ApiError('Invalid BOM detail response.', 502)
  return result
}

export function bomError(error) {
  if (error?.status === 0) return 'Cannot reach the backend. Check the connection and try again.'
  if (error?.status === 403) return 'Your role cannot perform this action, or the security check failed. Check your access and try again.'
  if (error?.status === 404) return 'The BOM or preview is unavailable. Preview the file again if it has expired.'
  if (error?.status === 413) return 'The file or workbook exceeds the server safety limits.'
  if (error?.status === 429) return 'Too many pending previews. Wait for earlier previews to expire.'
  if ([400, 415, 422].includes(error?.status)) return error.message || 'Check the file format and required columns.'
  return 'Unable to complete the BOM request. Please try again.'
}
