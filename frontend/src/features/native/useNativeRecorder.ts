import { useCallback, useEffect, useRef, useState } from 'react'
import type { RecorderStatus } from '../audio/useRecorder'
import { recordingFileName } from '../audio/recordingName'
import {
  isNativeApp,
  meetingApp,
  type FinishedRecording,
  type RecordingStatus,
} from './app'

export const READ_CHUNK_BYTES = 1024 * 1024
const POLL_MS = 1_000

async function readRecording(
  size: number,
  type: string,
  signal: AbortSignal,
): Promise<File> {
  if (!Number.isSafeInteger(size) || size <= 0) throw new Error('bản ghi trống')
  const parts: BlobPart[] = []
  let offset = 0
  while (offset < size) {
    signal.throwIfAborted()
    const { data } = await meetingApp.readRecording(offset, READ_CHUNK_BYTES)
    signal.throwIfAborted()
    // Không tạo mảng trung gian chứa từng ký tự của khối audio.
    const binary = atob(data)
    if (!binary.length || binary.length > size - offset)
      throw new Error('kích thước bản ghi không hợp lệ')
    const part = new Uint8Array(binary.length)
    for (let i = 0; i < binary.length; i++) part[i] = binary.charCodeAt(i)
    parts.push(part)
    offset += part.length
  }
  return new File(parts, recordingFileName('m4a'), { type })
}

/** Ghi âm bằng app: micro do app giữ nên tắt màn hình hoặc chuyển ứng dụng vẫn ghi tiếp.
 * `ready` là lúc trang nhận được file (đã có cấu hình tải lên). */
export function useNativeRecorder(
  onRecorded: (file: File, duration: number) => void,
  ready = true,
  maxDurationSec = 3600,
) {
  const [status, setStatus] = useState<RecorderStatus>('idle')
  const [elapsed, setElapsed] = useState(0)
  const [error, setError] = useState('')
  const recording = useRef(false)
  const collecting = useRef<AbortController | null>(null)
  const pending = useRef<FinishedRecording | null>(null)
  const alive = useRef(true)
  const onRecordedRef = useRef(onRecorded)
  useEffect(() => {
    onRecordedRef.current = onRecorded
  }, [onRecorded])

  const discard = useCallback(() => {
    collecting.current?.abort()
    collecting.current = null
    pending.current = null
    recording.current = false
    void meetingApp.discardRecording().catch(() => undefined)
  }, [])

  const collect = useCallback(async () => {
    if (collecting.current || (!recording.current && !pending.current)) return
    const controller = new AbortController()
    collecting.current = controller
    setStatus('reading')
    setError('')
    try {
      const done = pending.current ?? (await meetingApp.stopRecording())
      if (controller.signal.aborted) return
      recording.current = false
      pending.current = done
      const file = await readRecording(
        done.size,
        done.mime_type,
        controller.signal,
      )
      if (controller.signal.aborted) return
      discard()
      setStatus('stopped')
      if (done.interrupted) {
        setError(
          'Ghi âm bị gián đoạn. Hãy nghe lại phần đã ghi trước khi tải lên.',
        )
      }
      onRecordedRef.current(file, Math.round(done.duration_ms / 1000))
    } catch {
      if (controller.signal.aborted) return
      if (pending.current) {
        setStatus('read-error')
        setError(
          'Chưa lấy được bản ghi từ điện thoại. Rời trang sẽ xóa bản ghi này.',
        )
      } else {
        discard()
        setStatus('error')
        setError('Không dừng được bản ghi. Hãy thử ghi lại.')
      }
    } finally {
      if (collecting.current === controller) collecting.current = null
    }
  }, [discard])

  const follow = useCallback(
    (now: RecordingStatus) => {
      if (!alive.current || collecting.current || pending.current) return
      if (now.state === 'recording') {
        recording.current = true
        setStatus('recording')
        setElapsed(Math.floor(now.elapsed_ms / 1000))
      } else if (now.state === 'finished') {
        // Chỉ nhận file khi trang này đã theo dõi quá trình ghi.
        if (recording.current) void collect()
        else discard()
      } else if (recording.current) {
        discard()
        setStatus('error')
        setError('Ghi âm bị gián đoạn. Hãy thử lại.')
      }
    },
    [collect, discard],
  )

  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
      if (recording.current || pending.current || collecting.current) discard()
    }
  }, [discard])

  // App có thể đang ghi từ trước khi trang được nạp lại.
  useEffect(() => {
    if (!isNativeApp() || !ready) return
    let active = true
    meetingApp
      .recordingStatus()
      .then((now) => {
        if (active && !recording.current) follow(now)
      })
      .catch(() => undefined)
    return () => {
      active = false
    }
  }, [follow, ready])

  useEffect(() => {
    if (status !== 'recording') return
    const timer = setInterval(
      () =>
        void meetingApp
          .recordingStatus()
          .then((now) => {
            if (recording.current) follow(now)
          })
          .catch(() => undefined),
      POLL_MS,
    )
    return () => clearInterval(timer)
  }, [follow, status])

  async function start(consent: boolean) {
    if (!consent) {
      setError('Hãy xác nhận sự đồng ý trước khi bắt đầu ghi âm.')
      return
    }
    if (
      status === 'requesting' ||
      recording.current ||
      pending.current ||
      collecting.current
    )
      return
    setStatus('requesting')
    setError('')
    try {
      await meetingApp.startRecording(maxDurationSec)
      if (!alive.current) {
        await meetingApp.discardRecording()
        return
      }
      recording.current = true
      setElapsed(0)
      setStatus('recording')
    } catch (cause) {
      if (!alive.current) return
      const code = (cause as { code?: string } | null)?.code
      if (code === 'NOTIFICATIONS_DENIED') {
        setStatus('denied')
        setError(
          'Hãy bật thông báo của ứng dụng Biên bản và mục Ghi âm trong Cài đặt để có thể dừng ghi khi khóa màn hình.',
        )
        return
      }
      const denied = code === 'MICROPHONE_DENIED'
      setStatus(denied ? 'denied' : 'error')
      setError(
        denied
          ? 'Chưa có quyền micro. Mở phần cài đặt của điện thoại để cấp quyền micro cho app, hoặc chọn tải file audio.'
          : 'Không bắt đầu ghi âm được. Hãy thử lại.',
      )
    }
  }

  return {
    status,
    elapsed,
    error,
    start,
    stop: () => void collect(),
    cancel: () => {
      discard()
      setStatus('idle')
      setError('')
    },
    startUpload: () => setStatus('uploading'),
    finishUpload: () => setStatus('done'),
    cancelUpload: () => setStatus('stopped'),
  }
}
