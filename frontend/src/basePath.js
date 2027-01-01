/** Runtime URL prefix. Flask injects window.__BASE_PATH__ when serving the SPA. */

function normalize(raw) {
  let value = String(raw || '').trim()
  if (!value || value === '/' || value === '%%BASE_PATH%%') return ''
  if (!value.startsWith('/')) value = `/${value}`
  return value.replace(/\/+$/, '')
}

export function getBasePath() {
  if (typeof window !== 'undefined' && typeof window.__BASE_PATH__ === 'string') {
    return normalize(window.__BASE_PATH__)
  }
  return ''
}

export function withBase(path) {
  const prefix = getBasePath()
  let resolved = path == null ? '/' : String(path)
  if (!resolved.startsWith('/')) resolved = `/${resolved}`
  if (!prefix) return resolved
  if (resolved === prefix || resolved.startsWith(`${prefix}/`)) return resolved
  return `${prefix}${resolved}`
}

export const PORTFOLIO_URL = '/'
