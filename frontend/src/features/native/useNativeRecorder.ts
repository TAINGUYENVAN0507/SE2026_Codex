import { useCallback, useEffect, useRef, useState } from 'react'
import type { RecorderStatus } from '../audio/useRecorder'
import { recordingFileName } from '../audio/recordingName'
import { isNativeApp, meetingApp, type RecordingStatus } from './app'

export const READ_CHUNK_BYTES = 1024 * 1024
const POLL_MS = 1_000

async function readRecording(size: number, type: string): Promise<File> {
  const parts: BlobPart[] = []
  let offset = 0
  while (offset < size) {
    const { data } = await meetingApp.readRecording(offset, READ_CHUNK_BYTES)
    const part = Uint8Array.from(atob(data), (c) => c.charCodeAt(0))
    if (!part.length) throw new Error('bản ghi bị thiếu')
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
) {
  const [status, setStatus] = useState<RecorderStatus>('idle')
  const [elapsed, setElapsed] = useState(0)
  const [error, setError] = useState('')
  const recording = useRef(false)
  const collecting = useRef(false)
  const alive = useRef(true)
  const onRecordedRef = useRef(onRecorded)
  useEffect(() => {
    onRecordedRef.current = onRecorded
  }, [onRecorded])

  const collect = useCallback(async () => {
    if (collecting.current) return
    collecting.current = true
    recording.current = false
    try {
      const done = await meetingApp.stopRecording()
      const file = await readRecording(done.size, done.mime_type)
      if (alive.current) {
        setStatus('stopped')
        onRecordedRef.current(file, Math.round(done.duration_ms / 1000))
      }
      // Trang đã nhận, hoặc người dùng đã rời trang: bản trên điện thoại không còn cần nữa.
      await meetingApp.discardRecording()
    } catch {
      if (!alive.current) return
      setStatus('error')
      setError(
        'Chưa lấy được bản ghi từ điện thoại. Rời trang này rồi mở lại để thử lại.',
      )
    } finally {
      collecting.current = false
    }
  }, [])

  const follow = useCallback(
    (now: RecordingStatus) => {
      if (!alive.current || collecting.current) return
      if (now.state === 'recording') {
        recording.current = true
        setStatus('recording')
        setElapsed(Math.floor(now.elapsed_ms / 1000))
      } else if (now.state === 'finished') void collect()
      else if (recording.current) {
        recording.current = false
        setStatus('error')
        setError('Ghi âm bị gián đoạn. Hãy thử lại.')
      }
    },
    [collect],
  )

  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
      if (recording.current) {
        recording.current = false
        void meetingApp.discardRecording().catch(() => undefined)
      }
    }
  }, [])

  // App có thể đang ghi từ trước khi trang được nạp lại.
  useEffect(() => {
    if (!isNativeApp() || !ready) return
    meetingApp
      .recordingStatus()
      .then(follow)
      .catch(() => undefined)
  }, [follow, ready])

  useEffect(() => {
    if (status !== 'recording') return
    const timer = setInterval(
      () =>
        void meetingApp
          .recordingStatus()
          .then(follow)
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
    if (status === 'requesting' || status === 'recording') return
    setStatus('requesting')
    setError('')
    try {
      await meetingApp.startRecording()
      if (!alive.current) {
        await meetingApp.discardRecording()
        return
      }
      recording.current = true
      setElapsed(0)
      setStatus('recording')
    } catch (cause) {
      if (!alive.current) return
      const denied =
        (cause as { code?: string } | null)?.code === 'MICROPHONE_DENIED'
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
      recording.current = false
      setStatus('idle')
      void meetingApp.discardRecording().catch(() => undefined)
    },
    startUpload: () => setStatus('uploading'),
    finishUpload: () => setStatus('done'),
    cancelUpload: () => setStatus('stopped'),
  }
}
