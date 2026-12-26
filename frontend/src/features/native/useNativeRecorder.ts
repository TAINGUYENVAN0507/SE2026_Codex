import { useCallback, useEffect, useRef, useState } from 'react'
import type { RecorderStatus } from '../audio/useRecorder'
import { recordingFileName } from '../audio/recordingName'
import { DEFAULT_UPLOAD_CONFIG } from '../audio/validation'
import {
  isAndroidApp,
  isNativeApp,
  meetingApp,
  type FinishedRecording,
  type RecordingStatus,
} from './app'

export const READ_CHUNK_BYTES = 512 * 1024
const POLL_MS = 1_000
const ENABLE_NOTIFICATIONS =
  'Hãy bật thông báo của ứng dụng Biên bản và mục Ghi âm trong Cài đặt để có thể dừng ghi khi khóa màn hình.'

async function readRecording(
  size: number,
  type: string,
  signal: AbortSignal,
  ownerId?: string,
): Promise<File> {
  if (!Number.isSafeInteger(size) || size <= 0) throw new Error('bản ghi trống')
  const parts: Blob[] = []
  let offset = 0
  while (offset < size) {
    signal.throwIfAborted()
    const length = Math.min(READ_CHUNK_BYTES, size - offset)
    const { data } = await meetingApp.readRecording(offset, length, ownerId)
    signal.throwIfAborted()
    // Không tạo mảng trung gian chứa từng ký tự của khối audio.
    const binary = atob(data)
    if (!binary.length || binary.length > length)
      throw new Error('kích thước bản ghi không hợp lệ')
    const part = new Uint8Array(binary.length)
    for (let i = 0; i < binary.length; i++) part[i] = binary.charCodeAt(i)
    // Chuyển từng khối sang Blob để không giữ toàn bộ mảng byte trên heap JavaScript.
    parts.push(new Blob([part]))
    offset += part.length
  }
  return new File(parts, recordingFileName('m4a'), { type })
}

/** Ghi âm bằng app: micro do app giữ nên tắt màn hình hoặc chuyển ứng dụng vẫn ghi tiếp.
 * `ready` là lúc trang nhận được file (đã có cấu hình tải lên). */
export function useNativeRecorder(
  onRecorded: (file: File, duration: number) => void | boolean,
  ready = true,
  maxDurationSec = 3600,
  maxUploadMb = DEFAULT_UPLOAD_CONFIG.max_upload_mb,
  ownerId?: string,
) {
  const [status, setStatus] = useState<RecorderStatus>('idle')
  const [elapsed, setElapsed] = useState(0)
  const [error, setError] = useState('')
  const [canPause, setCanPause] = useState(false)
  const [paused, setPaused] = useState(false)
  const [levels, setLevels] = useState<number[]>([])
  const [changingPause, setChangingPause] = useState(false)
  const [oversizeBytes, setOversizeBytes] = useState(0)
  const overLimit =
    status === 'read-error' && oversizeBytes > maxUploadMb * 1024 * 1024
  const recording = useRef(false)
  // Mỗi thao tác đổi phiên hoặc trạng thái làm mất hiệu lực phản hồi đang chờ.
  const revision = useRef(0)
  const collecting = useRef<AbortController | null>(null)
  const pending = useRef<FinishedRecording | null>(null)
  const alive = useRef(true)
  const onRecordedRef = useRef(onRecorded)
  useEffect(() => {
    onRecordedRef.current = onRecorded
  }, [onRecorded])

  const discard = useCallback(() => {
    revision.current++
    collecting.current?.abort()
    collecting.current = null
    pending.current = null
    recording.current = false
    void meetingApp.discardRecording(ownerId).catch(() => undefined)
  }, [ownerId])

  const checkPending = useCallback(async () => {
    const file = pending.current
    if (!file) return
    const version = revision.current
    const now = await meetingApp.recordingStatus(ownerId).catch(() => null)
    if (
      !alive.current ||
      version !== revision.current ||
      pending.current !== file
    )
      return
    // Lỗi kết nối tạm thời không đủ để kết luận file đã mất.
    if (now?.state !== 'idle' && now?.state !== 'failed') return
    pending.current = null
    setOversizeBytes(0)
    setStatus('error')
    setError(
      'Bản ghi tạm đã hết hạn hoặc không còn trên điện thoại. Hãy ghi lại.',
    )
  }, [ownerId])

  const collect = useCallback(async () => {
    if (collecting.current || (!recording.current && !pending.current)) return
    revision.current++
    setChangingPause(false)
    const controller = new AbortController()
    collecting.current = controller
    setOversizeBytes(0)
    setStatus('reading')
    setError('')
    try {
      if (pending.current) {
        await checkPending()
        if (controller.signal.aborted || !pending.current) return
      }
      const done = pending.current ?? (await meetingApp.stopRecording(ownerId))
      if (controller.signal.aborted) return
      recording.current = false
      pending.current = done
      if (done.size > maxUploadMb * 1024 * 1024) {
        setStatus('read-error')
        setOversizeBytes(done.size)
        return
      }
      const file = await readRecording(
        done.size,
        done.mime_type,
        controller.signal,
        ownerId,
      )
      if (controller.signal.aborted) return
      // Chỉ bỏ bản tạm sau khi trang đã kiểm tra và nhận file.
      if (
        onRecordedRef.current(file, Math.round(done.duration_ms / 1000)) ===
        false
      ) {
        setStatus('read-error')
        return
      }
      discard()
      setStatus('stopped')
      if (done.interrupted) {
        setError(
          'Ghi âm bị gián đoạn. Hãy nghe lại phần đã ghi trước khi tải lên.',
        )
      } else if (done.size_limit_reached) {
        setError(
          'Đã dừng trước giới hạn dung lượng. Hãy nghe lại phần đã ghi trước khi gửi.',
        )
      }
    } catch {
      if (controller.signal.aborted) return
      if (pending.current) {
        setStatus('read-error')
        setError(
          'Chưa lấy được bản ghi từ điện thoại. Rời trang sẽ xóa bản ghi này.',
        )
        void checkPending()
      } else {
        discard()
        setStatus('error')
        setError('Không dừng được bản ghi. Hãy thử ghi lại.')
      }
    } finally {
      if (collecting.current === controller) collecting.current = null
    }
  }, [checkPending, discard, maxUploadMb, ownerId])

  const follow = useCallback(
    (now: RecordingStatus) => {
      if (!alive.current || collecting.current || pending.current) return
      if (now.state === 'recording') {
        recording.current = true
        setCanPause(!!now.can_pause)
        setPaused(!!now.paused)
        if (now.levels) setLevels(now.levels)
        setStatus('recording')
        setElapsed(Math.floor(now.elapsed_ms / 1000))
      } else if (now.state === 'finished') {
        // Android chỉ cho lấy lại khi tiến trình, máy chủ và tài khoản vẫn khớp.
        if (recording.current || (ownerId && now.recoverable)) {
          recording.current = true
          void collect()
        } else discard()
      } else if (recording.current) {
        discard()
        setStatus('error')
        setError('Ghi âm bị gián đoạn. Hãy thử lại.')
      }
    },
    [collect, discard, ownerId],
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
    if (!isNativeApp() || !ready || revision.current !== 0) return
    const version = revision.current
    let active = true
    meetingApp
      .recordingStatus(ownerId)
      .then((now) => {
        if (active && version === revision.current && !recording.current)
          follow(now)
      })
      .catch(() => undefined)
    return () => {
      active = false
    }
  }, [follow, ready, ownerId])

  useEffect(() => {
    if (status !== 'recording' || changingPause) return
    let active = true
    const timer = setInterval(() => {
      const version = revision.current
      void meetingApp
        .recordingStatus(ownerId)
        .then((now) => {
          if (active && version === revision.current && recording.current)
            follow(now)
        })
        .catch(() => undefined)
    }, POLL_MS)
    return () => {
      active = false
      clearInterval(timer)
    }
  }, [follow, status, ownerId, changingPause])

  useEffect(() => {
    if (!isAndroidApp() || status !== 'read-error') return
    const check = () => {
      if (!document.hidden && !collecting.current) void checkPending()
    }
    const timer = setInterval(check, 30_000)
    document.addEventListener('visibilitychange', check)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', check)
    }
  }, [checkPending, status])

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
    revision.current++
    setStatus('requesting')
    setError('')
    try {
      const started = await meetingApp.startRecording(
        maxDurationSec,
        maxUploadMb,
        ownerId,
      )
      if (!alive.current) {
        await meetingApp.discardRecording(ownerId)
        return
      }
      recording.current = true
      setCanPause(!!started?.can_pause)
      setPaused(false)
      setLevels([])
      setElapsed(0)
      setStatus('recording')
    } catch (cause) {
      if (!alive.current) return
      const code = (cause as { code?: string } | null)?.code
      if (code === 'NOTIFICATIONS_DENIED') {
        setStatus('denied')
        setError(ENABLE_NOTIFICATIONS)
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

  async function togglePause() {
    if (!recording.current || !canPause || changingPause || collecting.current)
      return
    const version = ++revision.current
    setChangingPause(true)
    setError('')
    try {
      const now = await meetingApp.setRecordingPaused(!paused, ownerId)
      if (version === revision.current && recording.current) follow(now)
    } catch (cause) {
      if (alive.current && version === revision.current && recording.current) {
        const code = (cause as { code?: string } | null)?.code
        setError(
          code === 'NOTIFICATIONS_DENIED'
            ? ENABLE_NOTIFICATIONS
            : 'Không đổi được trạng thái ghi âm. Hãy kiểm tra lại micro.',
        )
      }
    } finally {
      if (alive.current && version === revision.current) setChangingPause(false)
    }
  }

  return {
    pauseControl:
      canPause && status === 'recording'
        ? { paused, changingPause, togglePause }
        : undefined,
    levels,
    status,
    elapsed,
    overLimit,
    error: overLimit
      ? `Bản ghi vượt quá ${maxUploadMb} MB. Hãy cập nhật giới hạn sau khi máy chủ cho phép file lớn hơn.`
      : error,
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
