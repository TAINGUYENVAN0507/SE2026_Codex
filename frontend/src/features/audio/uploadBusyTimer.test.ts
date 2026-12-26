import { afterEach, expect, it, vi } from 'vitest'
import { uploadMeeting } from './uploadMeeting'

class Request {
  static sent: Request[] = []
  upload = { onprogress: null }
  onload: (() => void) | null = null
  onabort: (() => void) | null = null
  onerror: (() => void) | null = null
  withCredentials = false
  status = 503
  responseText = JSON.stringify({
    error: { code: 'SERVICE_UNAVAILABLE', message: 'busy' },
  })
  open() {}
  setRequestHeader() {}
  getResponseHeader() {
    return null
  }
  send() {
    Request.sent.push(this)
  }
  abort() {
    this.onabort?.()
  }
}
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  Request.sent = []
})

function startUpload(sameAccount: () => Promise<boolean>) {
  vi.useFakeTimers()
  vi.stubGlobal('XMLHttpRequest', Request)
  const upload = uploadMeeting(
    new File(['audio'], 'test.wav'),
    { title: 'Test', meetingDate: '2026-11-10', source: 'recording' },
    'test-key',
    vi.fn(),
    undefined,
    { sameAccount, waiting: vi.fn() },
  )
  void Request.sent[0].onload?.()
  return upload
}

it('không gửi lại sau 503 nếu đã đổi tài khoản', async () => {
  const sameAccount = vi.fn().mockResolvedValue(false)
  const upload = startUpload(sameAccount)
  const result = upload.promise.catch((error: Error) => error)
  await vi.advanceTimersByTimeAsync(2000)
  expect(Request.sent).toHaveLength(1)
  expect(sameAccount).toHaveBeenCalledOnce()
  expect(await result).toMatchObject({ code: 'UPLOAD_ACCOUNT_CHANGED' })
})

it('kiểm tra lại ở từng lần gửi sau 503 và dừng nếu xác minh thất bại', async () => {
  const sameAccount = vi
    .fn()
    .mockResolvedValueOnce(true)
    .mockRejectedValueOnce(new Error())
  const upload = startUpload(sameAccount)
  const result = upload.promise.catch((error: Error) => error)
  await vi.advanceTimersByTimeAsync(2000)
  expect(Request.sent).toHaveLength(2)
  void Request.sent[1].onload?.()
  await vi.advanceTimersByTimeAsync(2000)
  expect(Request.sent).toHaveLength(2)
  expect(sameAccount).toHaveBeenCalledTimes(2)
  expect(await result).toMatchObject({ code: 'UPLOAD_ACCOUNT_UNVERIFIED' })
})

it('hủy khi đang kiểm tra tài khoản thì không gửi thêm dù xác minh thành công', async () => {
  let complete!: (same: boolean) => void
  const account = new Promise<boolean>((resolve) => {
    complete = resolve
  })
  const upload = startUpload(() => account)
  await vi.advanceTimersByTimeAsync(2000)
  const rejected = expect(upload.promise).rejects.toMatchObject({
    code: 'UPLOAD_CANCELLED',
  })
  upload.abort()
  complete(true)
  await rejected
  await vi.advanceTimersByTimeAsync(1)
  expect(Request.sent).toHaveLength(1)
})

it('missing Retry-After waits 2 seconds; abort cancels a queued retry', async () => {
  vi.useFakeTimers()
  vi.stubGlobal('XMLHttpRequest', Request)
  const busy = vi.fn()
  const upload = uploadMeeting(
    new File(['audio'], 'test.wav'),
    { title: 'Test', meetingDate: '2026-11-10', source: 'upload' },
    'unchanged',
    vi.fn(),
    busy,
    { sameAccount: async () => true },
  )
  Request.sent[0].onload?.()
  await vi.advanceTimersByTimeAsync(0)
  expect(busy).toHaveBeenCalledWith(1, 2000)
  await vi.advanceTimersByTimeAsync(1999)
  expect(Request.sent).toHaveLength(1)
  await vi.advanceTimersByTimeAsync(1)
  expect(Request.sent).toHaveLength(2)
  Request.sent[1].onload?.()
  await vi.advanceTimersByTimeAsync(0)
  const rejected = expect(upload.promise).rejects.toMatchObject({
    code: 'UPLOAD_CANCELLED',
  })
  upload.abort()
  await rejected
  await vi.advanceTimersByTimeAsync(60_000)
  expect(Request.sent).toHaveLength(2)
})
