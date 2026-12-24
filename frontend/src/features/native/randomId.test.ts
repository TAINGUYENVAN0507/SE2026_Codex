import { afterEach, describe, expect, it, vi } from 'vitest'
import { randomId } from './randomId'

const UUID_V4 =
  /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/

afterEach(() => vi.unstubAllGlobals())

describe('randomId', () => {
  it('tạo UUID v4 khi trang mở bằng http trong mạng nội bộ', () => {
    // Ngoài HTTPS và localhost, trình duyệt không có crypto.randomUUID.
    const real = globalThis.crypto
    vi.stubGlobal('crypto', {
      getRandomValues: (bytes: Uint8Array<ArrayBuffer>) =>
        real.getRandomValues(bytes),
    })
    const ids = Array.from({ length: 200 }, randomId)
    for (const id of ids) expect(id).toMatch(UUID_V4)
    expect(new Set(ids).size).toBe(200)
  })

  it('dùng crypto.randomUUID khi có', () => {
    const randomUUID = vi.fn(() => '11111111-1111-4111-8111-111111111111')
    vi.stubGlobal('crypto', { randomUUID })
    expect(randomId()).toBe('11111111-1111-4111-8111-111111111111')
  })
})
