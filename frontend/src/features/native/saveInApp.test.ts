import { afterEach, describe, expect, it, vi } from 'vitest'
import { saveExport } from '../export/download'
import { installFakeApp } from '../../test/fakeApp'

afterEach(() => vi.unstubAllGlobals())

const file = new Blob(['%PDF-1.7 biên bản'], { type: 'application/pdf' })

describe('xuất biên bản trong app', () => {
  it('ghi file tạm rồi mở bảng chia sẻ của điện thoại', async () => {
    const calls = installFakeApp({
      'Filesystem.rmdir': () => undefined,
      'Filesystem.writeFile': () => ({ uri: 'file:///cache/xuat/a.pdf' }),
      'Share.share': () => ({}),
    })
    await saveExport(file, 'a.pdf')
    // File của lần xuất trước bị xóa trước khi ghi file mới.
    expect(calls.map(([name]) => name)).toEqual([
      'Filesystem.rmdir',
      'Filesystem.writeFile',
      'Share.share',
    ])
    const written = calls[1][1]
    expect(written).toMatchObject({ path: 'xuat/a.pdf', directory: 'CACHE' })
    const decoded = Uint8Array.from(atob(String(written.data)), (c) =>
      c.charCodeAt(0),
    )
    expect(new TextDecoder().decode(decoded)).toBe('%PDF-1.7 biên bản')
    expect(calls[2][1]).toMatchObject({ files: ['file:///cache/xuat/a.pdf'] })
  })

  it('báo lỗi khi không mở được bảng chia sẻ', async () => {
    installFakeApp({
      'Filesystem.rmdir': () => undefined,
      'Filesystem.writeFile': () => ({ uri: 'file:///cache/xuat/a.pdf' }),
      'Share.share': () => {
        throw new Error('Plugin unavailable')
      },
    })
    await expect(saveExport(file, 'a.pdf')).rejects.toThrow(
      'Plugin unavailable',
    )
  })

  it('cho phép đóng bảng chia sẻ và báo lỗi khi ghi file hỏng', async () => {
    installFakeApp({
      'Filesystem.rmdir': () => {
        throw new Error('chưa có thư mục')
      },
      'Filesystem.writeFile': () => ({ uri: 'file:///cache/xuat/a.pdf' }),
      'Share.share': () => {
        throw new Error('Share canceled')
      },
    })
    await expect(saveExport(file, 'a.pdf')).resolves.toBeUndefined()
    installFakeApp({
      'Filesystem.rmdir': () => undefined,
      'Filesystem.writeFile': () => {
        throw new Error('hết dung lượng')
      },
    })
    await expect(saveExport(file, 'a.pdf')).rejects.toThrow()
  })
})
