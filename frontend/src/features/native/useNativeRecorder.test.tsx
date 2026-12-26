import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useRecorder } from '../audio/useRecorder'
import { installFakeApp } from '../../test/fakeApp'
import { READ_CHUNK_BYTES } from './useNativeRecorder'

let state: string
let bytes: Uint8Array
let calls: ReturnType<typeof installFakeApp>
const discard = vi.fn()

function base64(part: Uint8Array) {
  return btoa(Array.from(part, (b) => String.fromCharCode(b)).join(''))
}

function install(overrides: Parameters<typeof installFakeApp>[0] = {}) {
  calls = installFakeApp({
    'MeetingApp.recordingStatus': () => ({ state, elapsed_ms: 4_200 }),
    'MeetingApp.startRecording': () => {
      state = 'recording'
    },
    'MeetingApp.stopRecording': () => {
      state = 'finished'
      return { size: bytes.length, duration_ms: 61_400, mime_type: 'audio/mp4' }
    },
    'MeetingApp.readRecording': ({ offset, length }) => ({
      data: base64(
        bytes.slice(Number(offset), Number(offset) + Number(length)),
      ),
    }),
    'MeetingApp.discardRecording': () => {
      state = 'idle'
      discard()
    },
    ...overrides,
  })
}

beforeEach(() => {
  state = 'idle'
  bytes = Uint8Array.from({ length: READ_CHUNK_BYTES + 500 }, (_, i) => i % 251)
  discard.mockClear()
  install()
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('ghi âm trong app điện thoại', () => {
  it('phản hồi trạng thái cũ không được dừng phiên ghi mới', async () => {
    vi.useFakeTimers()
    bytes = new Uint8Array(1)
    let resolveOld!: (status: object) => void
    const old = new Promise((resolve) => {
      resolveOld = resolve
    })
    const status = vi
      .fn()
      .mockResolvedValueOnce({ state: 'idle', elapsed_ms: 0 })
      .mockReturnValueOnce(old)
    install({ 'MeetingApp.recordingStatus': status })
    const recorded = vi.fn()
    const { result } = renderHook(() =>
      useRecorder(recorded, true, 3600, 200, 'user-a'),
    )
    await act(() => result.current.start(true))
    await act(() => vi.advanceTimersByTimeAsync(1000))
    expect(status).toHaveBeenCalledTimes(2)
    await act(async () => result.current.stop())
    expect(result.current.status).toBe('stopped')
    await act(() => result.current.start(true))
    await act(async () => {
      resolveOld({ state: 'finished', elapsed_ms: 1000, recoverable: true })
    })
    expect(result.current.status).toBe('recording')
    expect(recorded).toHaveBeenCalledOnce()
    expect(
      calls.filter(([name]) => name === 'MeetingApp.stopRecording'),
    ).toHaveLength(1)
  })

  it('hết hạn bản tạm phải thoát khỏi vòng lặp thử đọc lại', async () => {
    install({
      'MeetingApp.readRecording': () => {
        throw new Error('Lỗi đọc')
      },
    })
    const { result } = renderHook(() => useRecorder(vi.fn()))
    await act(() => result.current.start(true))
    await act(async () => result.current.stop())
    expect(result.current.status).toBe('read-error')
    state = 'idle'
    await act(async () => result.current.stop())
    expect(result.current.status).toBe('error')
    expect(result.current.error).toMatch(/hết hạn/)
    expect(discard).not.toHaveBeenCalled()
    await act(() => result.current.start(true))
    expect(result.current.status).toBe('recording')
  })

  it('phản hồi tạm dừng đến muộn không đổi trạng thái phiên mới', async () => {
    bytes = new Uint8Array(1)
    let complete!: (status: object) => void
    const paused = new Promise((resolve) => {
      complete = resolve
    })
    install({
      'MeetingApp.startRecording': () => {
        state = 'recording'
        return { state, elapsed_ms: 0, can_pause: true }
      },
      'MeetingApp.setRecordingPaused': () => paused,
    })
    const { result } = renderHook(() => useRecorder(vi.fn()))
    await act(() => result.current.start(true))
    act(() => {
      void result.current.pauseControl?.togglePause()
    })
    expect(result.current.pauseControl?.changingPause).toBe(true)
    await act(async () => result.current.stop())
    await act(() => result.current.start(true))
    await act(async () => {
      complete({
        state: 'recording',
        elapsed_ms: 9000,
        paused: true,
        can_pause: true,
      })
    })
    expect(result.current.pauseControl?.paused).toBe(false)
    expect(result.current.pauseControl?.changingPause).toBe(false)
    expect(result.current.elapsed).toBe(0)
  })

  it('không coi lỗi truy vấn trạng thái là bản tạm hết hạn', async () => {
    const recorded = vi.fn()
    bytes = new Uint8Array(1)
    install({
      'MeetingApp.recordingStatus': () => {
        throw new Error('Mất kết nối tạm thời')
      },
      'MeetingApp.readRecording': vi
        .fn()
        .mockRejectedValueOnce(new Error())
        .mockResolvedValue({ data: 'YQ==' }),
    })
    const { result } = renderHook(() => useRecorder(recorded))
    await act(() => result.current.start(true))
    await act(async () => result.current.stop())
    expect(result.current.status).toBe('read-error')
    expect(discard).not.toHaveBeenCalled()
    await act(async () => result.current.stop())
    expect(recorded).toHaveBeenCalledOnce()
    expect(discard).toHaveBeenCalledOnce()
  })

  it('kiểm tra bản tạm đã hết hạn khi quay lại ứng dụng dù file vượt giới hạn', async () => {
    install({
      'MeetingApp.stopRecording': () => {
        state = 'finished'
        return {
          size: 2 * 1024 * 1024,
          duration_ms: 1000,
          mime_type: 'audio/mp4',
        }
      },
    })
    const { result } = renderHook(() => useRecorder(vi.fn(), true, 600, 1))
    await act(() => result.current.start(true))
    await act(async () => result.current.stop())
    expect(result.current.overLimit).toBe(true)
    state = 'idle'
    await act(async () => {
      document.dispatchEvent(new Event('visibilitychange'))
    })
    expect(result.current.status).toBe('error')
    expect(result.current.overLimit).toBe(false)
    expect(result.current.error).toMatch(/hết hạn/)
    expect(discard).not.toHaveBeenCalled()
  })

  it('không ghi khi chưa xác nhận đồng ý', async () => {
    const { result } = renderHook(() => useRecorder(vi.fn()))
    await act(() => result.current.start(false))
    expect(result.current.error).toMatch(/đồng ý/)
    expect(calls.map(([name]) => name)).not.toContain(
      'MeetingApp.startRecording',
    )
  })

  it('dừng ghi thì đọc đủ bản ghi, đưa file m4a cho trang rồi xóa bản trong máy', async () => {
    const recorded = vi.fn()
    const { result } = renderHook(() => useRecorder(recorded))
    await act(() => result.current.start(true))
    expect(result.current.status).toBe('recording')
    act(() => result.current.stop())
    await waitFor(() => expect(recorded).toHaveBeenCalledTimes(1))
    const [file, seconds] = recorded.mock.calls[0] as [File, number]
    expect(seconds).toBe(61)
    expect(file.name).toMatch(/^Bản ghi \d{2}-\d{2}-\d{4} \d{2}\.\d{2}\.m4a$/)
    expect(file.name).not.toMatch(/[:/]/)
    expect(file.type).toBe('audio/mp4')
    expect(Buffer.from(await file.arrayBuffer()).equals(bytes)).toBe(true)
    await waitFor(() => expect(result.current.status).toBe('stopped'))
    expect(discard).toHaveBeenCalledTimes(1)
  })

  it('app tự dừng vì đủ 60 phút thì trang vẫn nhận bản ghi', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const recorded = vi.fn()
    const { result } = renderHook(() => useRecorder(recorded))
    await act(() => result.current.start(true))
    await act(() => vi.advanceTimersByTimeAsync(1_000))
    expect(result.current.elapsed).toBe(4)
    state = 'finished'
    await act(() => vi.advanceTimersByTimeAsync(1_000))
    await waitFor(() => expect(recorded).toHaveBeenCalledTimes(1))
  })

  it('giữ bản vượt giới hạn trước khi đọc, thử lại theo cấu hình mới rồi mới xóa', async () => {
    bytes = new Uint8Array(1024 * 1024 + 1)
    const recorded = vi.fn()
    const { result, rerender } = renderHook(
      (limit) => useRecorder(recorded, true, 600, limit, 'user-a'),
      { initialProps: 1 },
    )
    await act(() => result.current.start(true))
    await act(async () => result.current.stop())
    await waitFor(() => expect(result.current.status).toBe('read-error'))
    expect(result.current.error).toMatch(/1 MB/)
    expect(calls.some(([name]) => name === 'MeetingApp.readRecording')).toBe(
      false,
    )
    expect(discard).not.toHaveBeenCalled()
    rerender(2)
    act(() => result.current.stop())
    await waitFor(() => expect(recorded).toHaveBeenCalledOnce())
    expect(
      calls.filter(([name]) => name === 'MeetingApp.stopRecording'),
    ).toHaveLength(1)
    expect(calls).toContainEqual([
      'MeetingApp.readRecording',
      {
        offset: 1024 * 1024,
        length: 1,
        owner_id: 'user-a',
      },
    ])
    expect(discard).toHaveBeenCalledOnce()
  })

  it('không xóa bản tạm nếu trang từ chối nhận file', async () => {
    bytes = new Uint8Array(4)
    const accept = vi.fn().mockReturnValueOnce(false).mockReturnValueOnce(true)
    const { result } = renderHook(() => useRecorder(accept))
    await act(() => result.current.start(true))
    act(() => result.current.stop())
    await waitFor(() => expect(result.current.status).toBe('read-error'))
    expect(discard).not.toHaveBeenCalled()
    act(() => result.current.stop())
    await waitFor(() => expect(result.current.status).toBe('stopped'))
    expect(discard).toHaveBeenCalledOnce()
  })

  it('chỉ lấy bản chưa nhận sau tải lại khi Android xác nhận chủ phiên', async () => {
    bytes = new Uint8Array(4)
    install({
      'MeetingApp.recordingStatus': ({ owner_id }) => ({
        state: 'finished',
        recoverable: owner_id === 'user-a',
        elapsed_ms: 4000,
      }),
      'MeetingApp.stopRecording': () => ({
        size: 4,
        duration_ms: 4000,
        mime_type: 'audio/mp4',
        size_limit_reached: true,
      }),
    })
    const recorded = vi.fn()
    const { result } = renderHook(() =>
      useRecorder(recorded, true, 600, 1, 'user-a'),
    )
    await waitFor(() => expect(recorded).toHaveBeenCalledOnce())
    expect(result.current.error).toMatch(/dung lượng/)
    expect(calls.map(([name]) => name)).not.toContain(
      'MeetingApp.startRecording',
    )
    expect(calls.at(-1)).toEqual([
      'MeetingApp.discardRecording',
      { owner_id: 'user-a' },
    ])
  })

  it('mở lại trang khi app đang ghi thì tiếp tục hiện trạng thái ghi', async () => {
    state = 'recording'
    const { result } = renderHook(() => useRecorder(vi.fn()))
    await waitFor(() => expect(result.current.status).toBe('recording'))
    expect(result.current.elapsed).toBe(4)
  })

  it('rời trang khi đang ghi thì hủy và xóa bản ghi', async () => {
    const { result, unmount } = renderHook(() => useRecorder(vi.fn()))
    await act(() => result.current.start(true))
    unmount()
    await waitFor(() => expect(discard).toHaveBeenCalledTimes(1))
  })

  it('rời trang khi đang lấy bản ghi thì xóa bản trong máy, không đưa file cho trang', async () => {
    let release = () => {}
    const reading = new Promise<void>((resolve) => (release = resolve))
    install({
      'MeetingApp.readRecording': async () => {
        await reading
        return { data: base64(bytes) }
      },
    })
    const recorded = vi.fn()
    const { result, unmount } = renderHook(() => useRecorder(recorded))
    await act(() => result.current.start(true))
    act(() => result.current.stop())
    unmount()
    release()
    await waitFor(() => expect(discard).toHaveBeenCalledTimes(1))
    expect(recorded).not.toHaveBeenCalled()
  })

  it('từ chối quyền micro thì báo cách xử lý', async () => {
    install({
      'MeetingApp.startRecording': () => {
        throw Object.assign(new Error('x'), { code: 'MICROPHONE_DENIED' })
      },
    })
    const { result } = renderHook(() => useRecorder(vi.fn()))
    await act(() => result.current.start(true))
    expect(result.current.status).toBe('denied')
    expect(result.current.error).toMatch(/quyền micro/)
  })

  it('hướng dẫn bật thông báo khi Android không thể hiển thị nút dừng ghi', async () => {
    install({
      'MeetingApp.startRecording': () => {
        throw Object.assign(new Error('x'), { code: 'NOTIFICATIONS_DENIED' })
      },
    })
    const { result } = renderHook(() => useRecorder(vi.fn()))
    await act(() => result.current.start(true))
    expect(result.current.status).toBe('denied')
    expect(result.current.error).toMatch(/thông báo/i)
    expect(result.current.error).not.toMatch(/quyền micro/)
  })

  it('không báo đã ghi tiếp nếu người dùng tắt thông báo trong lúc nghỉ', async () => {
    install({
      'MeetingApp.recordingStatus': () => ({
        state: 'recording',
        paused: true,
        can_pause: true,
        elapsed_ms: 4000,
      }),
      'MeetingApp.setRecordingPaused': () => {
        throw Object.assign(new Error(), { code: 'NOTIFICATIONS_DENIED' })
      },
    })
    const { result } = renderHook(() => useRecorder(vi.fn()))
    await waitFor(() => expect(result.current.pauseControl?.paused).toBe(true))
    await act(async () => result.current.pauseControl?.togglePause())
    expect(result.current.pauseControl?.paused).toBe(true)
    expect(result.current.error).toMatch(/thông báo/i)
  })

  it('đọc thiếu dữ liệu thì chỉ giữ bản tạm đến khi rời trang', async () => {
    install({ 'MeetingApp.readRecording': () => ({ data: '' }) })
    const recorded = vi.fn()
    const { result, unmount } = renderHook(() => useRecorder(recorded))
    await act(() => result.current.start(true))
    act(() => result.current.stop())
    await waitFor(() => expect(result.current.status).toBe('read-error'))
    expect(recorded).not.toHaveBeenCalled()
    expect(discard).not.toHaveBeenCalled()
    unmount()
    expect(discard).toHaveBeenCalledTimes(1)
    expect(state).toBe('idle')
  })

  it('không chuyển bản ghi đã dừng từ phiên cũ sang trang mới', async () => {
    state = 'finished'
    const recorded = vi.fn()
    renderHook(() => useRecorder(recorded))
    await waitFor(() => expect(discard).toHaveBeenCalledTimes(1))
    expect(recorded).not.toHaveBeenCalled()
    expect(calls.map(([name]) => name)).not.toContain(
      'MeetingApp.readRecording',
    )
  })

  it('rời trang lúc đọc bị treo thì xóa ngay, không dọn nhầm phiên sau', async () => {
    let fail = () => {}
    const pending = new Promise<never>((_, reject) => {
      fail = () => reject(new Error('mất kết nối'))
    })
    install({ 'MeetingApp.readRecording': () => pending })
    const { result, unmount } = renderHook(() => useRecorder(vi.fn()))
    await act(() => result.current.start(true))
    await act(async () => result.current.stop())
    unmount()
    expect(discard).toHaveBeenCalledTimes(1)
    state = 'recording'
    await act(async () => fail())
    expect(state).toBe('recording')
  })

  it('giữ phần đã ghi và cảnh báo khi iOS không ghi tiếp được', async () => {
    bytes = new Uint8Array(4)
    install({
      'MeetingApp.stopRecording': () => ({
        size: 4,
        duration_ms: 12_000,
        mime_type: 'audio/mp4',
        interrupted: true,
      }),
    })
    const recorded = vi.fn()
    const { result } = renderHook(() => useRecorder(recorded))
    await act(() => result.current.start(true))
    await act(async () => result.current.stop())
    expect(recorded).toHaveBeenCalledTimes(1)
    expect(result.current.error).toMatch(/gián đoạn/)
    expect(discard).toHaveBeenCalledTimes(1)
  })
})
