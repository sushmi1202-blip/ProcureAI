import { writeFile } from 'node:fs/promises'
import { pathToFileURL } from 'node:url'

function httpsOrigin(value, name) {
  let url
  try { url = new URL(value) } catch { throw new Error(`${name} must be an HTTPS origin.`) }
  if (url.protocol !== 'https:' || url.username || url.password || url.pathname !== '/' || url.search || url.hash) {
    throw new Error(`${name} must be an HTTPS origin without credentials or a path.`)
  }
  return url.origin
}

export function netlifyRedirects(renderOrigin, frontendOrigin) {
  const frontend = httpsOrigin(frontendOrigin, 'VITE_API_BASE_URL')
  if (!renderOrigin) return null // Direct API requests are also supported.
  const upstream = httpsOrigin(renderOrigin, 'RENDER_API_ORIGIN')
  if (upstream === frontend) throw new Error('The proxy upstream must differ from the frontend origin.')
  return `/api/* ${upstream}/api/:splat 200!\n`
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const redirects = netlifyRedirects(process.env.RENDER_API_ORIGIN, process.env.VITE_API_BASE_URL)
  if (redirects) await writeFile('dist/_redirects', redirects, 'utf8')
}
