import { describe, expect, it } from 'vitest'
import { createDevProxy } from './proxyConfig'

function bypass(url: string) {
  return createDevProxy({})['/api'].bypass({ url })
}

describe('FE-02 dev API proxy', () => {
  it('keeps the API path and defaults to the local backend', () => {
    expect(createDevProxy({})).toEqual({
      '/api': expect.objectContaining({
        target: 'http://localhost:8000',
        changeOrigin: true,
      }),
    })
  })

  it('uses the configured backend without rewriting the API prefix', () => {
    expect(
      createDevProxy({ VITE_API_PROXY_TARGET: 'http://localhost:8010' }),
    ).toEqual({
      '/api': expect.objectContaining({
        target: 'http://localhost:8010',
        changeOrigin: true,
      }),
    })
  })

  // Máy chủ demo mở ra Internet qua cổng này: /metrics, /docs của backend không được lộ (PRIV-10).
  it.each([
    '/api/v1/../../metrics',
    '/api/v1/%2e%2e/%2E%2E/metrics',
    '/api/..',
    '/api/v1/..\\..\\metrics',
    '/apimetrics',
    '//api/v1/meetings',
  ])('answers 404 for %s instead of leaving /api/', (url) => {
    expect(bypass(url)).toBe(false)
  })

  it.each([
    '/api/v1/meetings?q=../..&page=1',
    '/api/v1/meetings/3f2a/export?format=pdf',
  ])('still forwards %s', (url) => {
    expect(bypass(url)).toBeUndefined()
  })
})
