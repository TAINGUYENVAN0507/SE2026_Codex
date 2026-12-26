import { afterEach, describe, expect, it, vi } from 'vitest'
import { uploadMeeting } from './uploadMeeting'

class FakeXHR {
  static instances: FakeXHR[] = []
  upload = { onprogress: null as ((event: ProgressEvent) => void) | null }
  onload: (() => void) | null = null
  onerror: (() => void) | null = null
  onabort: (() => void) | null = null
  status = 0
  responseText = ''
  withCredentials = false
  headers: Record<string, string> = {}
  body?: FormData
  method = ''
  url = ''
  constructor() {
    FakeXHR.instances.push(this)
  }
  open(method: string, url: string) {
    this.method = method
    this.url = url
  }
  setRequestHeader(key: string, value: string) {
    this.headers[key] = value
  }
  send(body: FormData) {
    this.body = body
  }
  abort() {
    this.onabort?.()
  }
  progress(loaded: number, total: number) {
    this.upload.onprogress?.({
      lengthComputable: true,
      loaded,
      total,
    } as ProgressEvent)
  }
  finish(status: number, body: unknown) {
    this.status = status
    this.responseText = JSON.stringify(body)
    this.onload?.()
  }
}

const originalXHR = globalThis.XMLHttpRequest
afterEach(() => {
  globalThis.XMLHttpRequest = originalXHR
  FakeXHR.instances = []
})
const file = new File(['audio'], 'meeting.wav', { type: 'audio/wav' })
const form = {
  title: 'Họp',
  meetingDate: '2026-10-22',
  source: 'upload' as const,
}

describe('FE-05 XHR upload', () => {
  it('có mạng trở lại thì kiểm tra tài khoản và gửi lại đúng một lần với cùng khóa', async () => {
    globalThis.XMLHttpRequest = FakeXHR as unknown as typeof XMLHttpRequest
    const waiting = vi.fn()
    const sameAccount = vi.fn().mockResolvedValue(true)
    const upload = uploadMeeting(file, form, 'key', vi.fn(), undefined, {
      waiting,
      sameAccount,
    })
    FakeXHR.instances[0].onerror?.()
    expect(waiting).toHaveBeenCalledOnce()
    window.dispatchEvent(new Event('online'))
    window.dispatchEvent(new Event('online'))
    await vi.waitFor(() => expect(FakeXHR.instances).toHaveLength(2))
    expect(sameAccount).toHaveBeenCalledOnce()
    expect(FakeXHR.instances[1].headers['Idempotency-Key']).toBe('key')
    expect(FakeXHR.instances[1].body?.get('file')).toBe(file)
    FakeXHR.instances[1].onerror?.()
    await expect(upload.promise).rejects.toBeInstanceOf(Error)
    expect(waiting).toHaveBeenCalledOnce()
  })

  it('không gửi lại sau khi đổi tài khoản hoặc hủy tải lên', async () => {
    globalThis.XMLHttpRequest = FakeXHR as unknown as typeof XMLHttpRequest
    const sameAccount = vi.fn().mockResolvedValue(false)
    const options = { waiting: vi.fn(), sameAccount }
    const upload = uploadMeeting(file, form, 'one', vi.fn(), undefined, options)
    FakeXHR.instances[0].onerror?.()
    window.dispatchEvent(new Event('online'))
    await expect(upload.promise).rejects.toBeInstanceOf(Error)
    const canceled = uploadMeeting(
      file,
      form,
      'two',
      vi.fn(),
      undefined,
      options,
    )
    FakeXHR.instances[1].onerror?.()
    canceled.abort()
    window.dispatchEvent(new Event('online'))
    await expect(canceled.promise).rejects.toMatchObject({
      code: 'UPLOAD_CANCELLED',
    })
    expect(sameAccount).toHaveBeenCalledOnce()
    expect(FakeXHR.instances).toHaveLength(2)
  })

  it('hết 30 giây ngoại tuyến thì ngừng chờ mạng', async () => {
    vi.useFakeTimers()
    const offline = vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    try {
      globalThis.XMLHttpRequest = FakeXHR as unknown as typeof XMLHttpRequest
      const sameAccount = vi.fn().mockResolvedValue(true)
      const upload = uploadMeeting(file, form, 'key', vi.fn(), undefined, {
        waiting: vi.fn(),
        sameAccount,
      })
      FakeXHR.instances[0].onerror?.()
      vi.advanceTimersByTime(30_000)
      await expect(upload.promise).rejects.toBeInstanceOf(Error)
      window.dispatchEvent(new Event('online'))
      expect(sameAccount).not.toHaveBeenCalled()
    } finally {
      offline.mockRestore()
      vi.useRealTimers()
    }
  })

  it('sends multipart with consent and idempotency key; reports progress', async () => {
    globalThis.XMLHttpRequest = FakeXHR as unknown as typeof XMLHttpRequest
    const onProgress = vi.fn()
    const upload = uploadMeeting(file, form, 'same-key', onProgress)
    const xhr = FakeXHR.instances[0]
    expect([xhr.method, xhr.url, xhr.headers['Idempotency-Key']]).toEqual([
      'POST',
      '/api/v1/meetings',
      'same-key',
    ])
    expect(xhr.body?.get('file')).toBe(file)
    expect(xhr.body?.get('consent_confirmed')).toBe('true')
    xhr.progress(5, 10)
    xhr.progress(10, 10)
    expect(onProgress.mock.calls.map(([value]) => value)).toEqual([50, 100])
    xhr.finish(201, { meeting: { id: 'meeting-1' }, job: {} })
    expect((await upload.promise).meeting.id).toBe('meeting-1')
  })

  it('cancel rejects and retry uses the same key', async () => {
    globalThis.XMLHttpRequest = FakeXHR as unknown as typeof XMLHttpRequest
    const first = uploadMeeting(file, form, 'retry-key', vi.fn())
    first.abort()
    await expect(first.promise).rejects.toMatchObject({
      code: 'UPLOAD_CANCELLED',
    })
    const retry = uploadMeeting(file, form, 'retry-key', vi.fn())
    expect(
      FakeXHR.instances.map((xhr) => xhr.headers['Idempotency-Key']),
    ).toEqual(['retry-key', 'retry-key'])
    FakeXHR.instances[1].finish(201, { meeting: { id: 'ok' } })
    await expect(retry.promise).resolves.toHaveProperty('meeting.id', 'ok')
  })

  it.each([
    [400, 'BAD_REQUEST'],
    [409, 'CONFLICT'],
    [413, 'FILE_TOO_LARGE'],
    [415, 'UNSUPPORTED_MEDIA_TYPE'],
    [422, 'CONSENT_REQUIRED'],
  ])('maps HTTP %i / %s to a Vietnamese ApiError', async (status, code) => {
    globalThis.XMLHttpRequest = FakeXHR as unknown as typeof XMLHttpRequest
    const request = uploadMeeting(file, form, 'key', vi.fn())
    FakeXHR.instances[0].finish(status, {
      error: {
        code,
        message: 'Backend message',
        details: null,
        request_id: null,
      },
    })
    await expect(request.promise).rejects.toMatchObject({
      name: 'ApiError',
      code,
      message: expect.not.stringContaining('Backend message'),
    })
  })
})
