import { afterEach, describe, expect, it } from 'vitest'
import { getBasePath, PORTFOLIO_URL, withBase } from './basePath'

afterEach(() => {
  window.__BASE_PATH__ = ''
})

describe('basePath', () => {
  it('leaves root paths unchanged when unset', () => {
    window.__BASE_PATH__ = ''
    expect(getBasePath()).toBe('')
    expect(withBase('/api/health')).toBe('/api/health')
    expect(PORTFOLIO_URL).toBe('/')
  })

  it('prefixes API paths under /money without doubling', () => {
    window.__BASE_PATH__ = '/money'
    expect(getBasePath()).toBe('/money')
    expect(withBase('/api/health')).toBe('/money/api/health')
    expect(withBase('/money/api/health')).toBe('/money/api/health')
  })

  it('ignores the Flask placeholder string', () => {
    window.__BASE_PATH__ = '%%BASE_PATH%%'
    expect(getBasePath()).toBe('')
    expect(withBase('/login')).toBe('/login')
  })
})
