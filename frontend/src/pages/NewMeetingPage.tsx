import { PhoneRecording } from '../features/audio/PhoneRecording'
import { PhoneHeader, SymbolIcon } from '../components/PhoneUI'
import { usePhone } from '../components/usePhone'
import { meetingDay } from '../features/meetings/dateTime'
import { useEffect, useRef, useState } from 'react'
import { ArrowLeftIcon } from '@phosphor-icons/react/dist/csr/ArrowLeft'
import { ArrowRightIcon } from '@phosphor-icons/react/dist/csr/ArrowRight'
import { CaretDownIcon } from '@phosphor-icons/react/dist/csr/CaretDown'
import { FileAudioIcon } from '@phosphor-icons/react/dist/csr/FileAudio'
import { MicrophoneIcon } from '@phosphor-icons/react/dist/csr/Microphone'
import { StopIcon } from '@phosphor-icons/react/dist/csr/Stop'
import { UploadSimpleIcon } from '@phosphor-icons/react/dist/csr/UploadSimple'
import { Link, useNavigate } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Topbar } from '../components/Topbar'
import { useObjectUrl } from '../features/audio/useObjectUrl'
import { useIdempotencyKey } from '../features/audio/useIdempotencyKey'
import { useRecorder } from '../features/audio/useRecorder'
import { useMe } from '../features/auth/useMe'
import { uploadMeeting } from '../features/audio/uploadMeeting'
import { ApiError } from '../api/errors'
import { getConfig, getMe } from '../api/client'
import {
  validateAudio,
  validateAudioDuration,
} from '../features/audio/validation'
import { isAndroidApp, isNativeApp } from '../features/native/app'
import { RecordingTopbar } from '../features/native/RecordingTopbar'
import { formatTime } from '../features/meetings/model'
import { useUnsavedDraft } from '../features/meetings/useUnsavedDraft'

// Nguồn nghe thử chỉ nhận mã tệp tạm của chính trang đang mở.
function localPreviewUrl(source: string | undefined) {
  const prefix = `blob:${window.location.origin}/`
  if (!source?.startsWith(prefix)) return undefined
  const id = source.slice(prefix.length)
  if (!id || id === '.' || id === '..') return undefined
  return prefix + encodeURIComponent(id)
}

export function NewMeetingPage() {
  const ownerId = useMe().data?.user.id
  return <MeetingForm key={ownerId} ownerId={ownerId} />
}

function MeetingForm({ ownerId }: { ownerId?: string }) {
  const saved = useRef(false)
  const phone = usePhone()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const configuration = useQuery({
    queryKey: ['config'],
    queryFn: getConfig,
    staleTime: 60_000,
    retry: false,
  })
  const uploadConfig = configuration.data
  const [mode, setMode] = useState<'upload' | 'record'>('upload')
  const [file, setFile] = useState<File>()
  const [fileOrigin, setFileOrigin] = useState<'upload' | 'recording'>('upload')
  const [duration, setDuration] = useState(0)
  const [title, setTitle] = useState('')
  const [date, setDate] = useState(() => meetingDay(new Date()))
  const [numSpeakers, setNumSpeakers] = useState('')
  const [consent, setConsent] = useState(false)
  const [error, setError] = useState('')
  const [dateError, setDateError] = useState<{
    message: string
    invalid: boolean
  } | null>(null)
  const advancedOptions = useRef<HTMLDetailsElement>(null)
  const [retryUpload, setRetryUpload] = useState(false)
  const [keyGeneration, setKeyGeneration] = useState(0)
  const [dragging, setDragging] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [progress, setProgress] = useState(0)
  const [uploadStatus, setUploadStatus] = useState('')
  const waitingForServer =
    uploading && uploadStatus.startsWith('Máy chủ đang bận.')
  const activeUpload = useRef<ReturnType<typeof uploadMeeting> | null>(null)
  const picker = useRef<HTMLInputElement>(null)
  const alive = useRef(true)
  const previewUrl = localPreviewUrl(useObjectUrl(file))
  const idempotencyKey = useIdempotencyKey(
    file ?? null,
    JSON.stringify({
      title: title.trim(),
      date,
      numSpeakers,
      source: fileOrigin,
      keyGeneration,
    }),
  )
  const record = useRecorder(
    (recordedFile, seconds) => {
      if (!choose(recordedFile, 'recording')) return false
      setMode('record')
      setDuration(seconds)
      return true
    },
    Boolean(uploadConfig),
    uploadConfig?.max_duration_sec,
    uploadConfig?.max_upload_mb,
    ownerId,
  )
  const durationError = uploadConfig
    ? validateAudioDuration(duration, uploadConfig.max_duration_sec)
    : null
  const recording = record.status === 'recording'
  const reading = record.status === 'reading'
  const readFailed = record.status === 'read-error'
  const recordingPending = recording || reading || readFailed
  const unsavedRecording =
    recordingPending || (fileOrigin === 'recording' && !!file)
  // App có thể đang ghi từ trước khi trang được nạp lại: hiện ngay phần ghi âm.
  const shownMode = recordingPending ? 'record' : mode
  const requesting = record.status === 'requesting'
  const sourceLocked =
    recordingPending || requesting || uploading || !uploadConfig

  function recorderMessage() {
    if (reading) return 'Đang lấy bản ghi từ điện thoại…'
    if (record.overLimit)
      return 'Bản ghi còn trên điện thoại. Rời trang sẽ xóa bản tạm.'
    if (readFailed) return 'Bạn có thể thử lấy lại bản ghi hoặc hủy.'
    if (record.pauseControl?.paused) return 'Đã tạm dừng ghi âm'
    if (recording && uploadConfig) {
      const seconds = uploadConfig.max_duration_sec
      const limit =
        seconds % 60 === 0 ? `${seconds / 60} phút` : `${seconds} giây`
      return `Đang ghi âm · tối đa ${limit}`
    }
    if (requesting) return 'Đang chờ quyền micro…'
    if (!file) return 'Xác nhận sự đồng ý rồi bấm bắt đầu.'
    return fileOrigin === 'recording'
      ? 'Đã ghi xong. Nghe thử bên dưới hoặc bấm Ghi lại.'
      : 'Đã chọn file audio. Bấm Ghi lại để ghi bản mới.'
  }

  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
      activeUpload.current?.abort()
    }
  }, [])
  useUnsavedDraft(unsavedRecording || uploading)

  function choose(selected: File, source: 'upload' | 'recording' = 'upload') {
    if (uploading || !uploadConfig) return false
    const invalid = validateAudio(selected, uploadConfig)
    if (invalid) {
      setError(invalid)
      return false
    }
    setRetryUpload(false)
    setFile(selected)
    setFileOrigin(source)
    setDuration(0)
    setError('')
    if (!title.trim()) {
      const base = selected.name.replace(/\.[^.]+$/, '')
      setTitle(
        (source === 'recording' ? base : base.replace(/[_-]/g, ' '))
          .slice(0, 200)
          .replace(/[\uD800-\uDBFF]$/, ''),
      )
    }
    return true
  }
  async function submit() {
    if (
      !file ||
      !uploadConfig ||
      !consent ||
      !idempotencyKey ||
      recordingPending ||
      requesting ||
      uploading
    )
      return
    const invalid = validateAudio(file, uploadConfig) || durationError
    if (invalid) {
      setError(invalid)
      return
    }
    setError('')
    setDateError(null)
    setRetryUpload(false)
    setProgress(0)
    setUploadStatus('Đang tải bản ghi lên máy chủ…')
    setUploading(true)
    if (fileOrigin === 'recording') record.startUpload()
    const upload = uploadMeeting(
      file,
      {
        title: title.trim(),
        meetingDate: date,
        numSpeakers,
        source: fileOrigin,
      },
      idempotencyKey,
      (percent) => {
        setProgress(percent)
        if (percent === 0) setUploadStatus('Đang tải bản ghi lên máy chủ…')
      },
      (retry, wait) =>
        setUploadStatus(
          `Máy chủ đang bận. Thử lại sau ${Math.ceil(wait / 1000)} giây (lượt ${retry}/3).`,
        ),
      ownerId
        ? {
            waiting: isAndroidApp()
              ? () =>
                  setUploadStatus(
                    'Mất kết nối. App sẽ thử gửi lại một lần trong 30 giây.',
                  )
              : undefined,
            sameAccount: async () => (await getMe()).user.id === ownerId,
          }
        : undefined,
    )
    activeUpload.current = upload
    try {
      const result = await upload.promise
      if (!alive.current) return
      // Trang chi tiết nghe từ máy chủ. Không giữ file trong bộ nhớ dùng chung.
      saved.current = true
      setFile(undefined)
      void queryClient.invalidateQueries({ queryKey: ['meetings'] })
      if (fileOrigin === 'recording') record.finishUpload()
      navigate(`/meetings/${result.meeting.id}`)
    } catch (cause) {
      if (!alive.current) return
      const reusedKey =
        cause instanceof ApiError &&
        cause.status === 422 &&
        cause.code === 'IDEMPOTENCY_KEY_REUSED'
      // Chỉ cấp khóa mới cho payload bị từ chối, không tự gửi lại hoặc bỏ file đã chọn.
      if (reusedKey) setKeyGeneration((generation) => generation + 1)
      setRetryUpload(
        reusedKey ||
          (cause instanceof ApiError &&
            cause.status === 503 &&
            cause.code === 'SERVICE_UNAVAILABLE'),
      )
      setUploadStatus(
        cause instanceof ApiError && cause.code === 'UPLOAD_CANCELLED'
          ? 'Đã hủy tải lên. Bản ghi vẫn ở trên máy, bạn có thể thử lại.'
          : '',
      )
      if (cause instanceof ApiError && cause.code !== 'UPLOAD_CANCELLED') {
        const dateRejected =
          Array.isArray(cause.details) &&
          cause.details.some(
            (item) =>
              typeof item === 'object' &&
              item !== null &&
              'loc' in item &&
              Array.isArray(item.loc) &&
              item.loc.includes('meeting_date'),
          )
        if (
          cause.status === 422 &&
          cause.code === 'VALIDATION_ERROR' &&
          (dateRejected || cause.details === null)
        ) {
          // Lỗi nghiệp vụ ngày không hợp lệ có thể không trả vị trí trường.
          setDateError({
            invalid: dateRejected,
            message: dateRejected
              ? 'Ngày họp chưa hợp lệ. Hãy chọn lại ngày rồi thử lại.'
              : 'Thông tin chưa hợp lệ. Hãy kiểm tra ngày họp và tiêu đề rồi thử lại.',
          })
          if (advancedOptions.current) advancedOptions.current.open = true
        } else setError(cause.message)
      } else if (!(cause instanceof ApiError))
        setError('Không thể tải file lên. Hãy thử lại.')
      if (fileOrigin === 'recording') record.cancelUpload()
    } finally {
      activeUpload.current = null
      if (alive.current) setUploading(false)
    }
  }
  return (
    <>
      {isNativeApp() ? (
        <RecordingTopbar
          dirty={unsavedRecording}
          recording={recording}
          saved={saved}
        />
      ) : (
        <Topbar />
      )}
      {phone && recording ? (
        <PhoneRecording
          title={title}
          record={record}
          onDiscard={() => {
            record.cancel()
            if (!file) {
              saved.current = true
              navigate('/meetings')
            }
          }}
        />
      ) : (
        <main
          className="new-page"
          data-file={Boolean(file)}
          data-pending={recordingPending}
        >
          {phone ? (
            <PhoneHeader title={file ? 'Bản ghi' : 'Cuộc họp mới'} />
          ) : (
            <>
              <Link to="/meetings" className="back-link">
                <ArrowLeftIcon />
                Cuộc họp
              </Link>
              <h1>Tạo cuộc họp mới</h1>
              <p className="page-description">
                Tải audio hoặc ghi âm để bắt đầu biên bản.
              </p>
            </>
          )}
          <form
            className="create-card"
            onSubmit={(e) => {
              e.preventDefault()
              void submit()
            }}
          >
            <div className="create-source">
              <div
                className="source-tabs"
                role="group"
                aria-label="Nguồn audio"
              >
                <button
                  type="button"
                  aria-pressed={shownMode === 'upload'}
                  className={shownMode === 'upload' ? 'selected' : ''}
                  onClick={() => setMode('upload')}
                  disabled={sourceLocked}
                >
                  <UploadSimpleIcon />
                  Tải file audio
                </button>
                <button
                  type="button"
                  aria-pressed={shownMode === 'record'}
                  className={shownMode === 'record' ? 'selected' : ''}
                  onClick={() => setMode('record')}
                  disabled={sourceLocked}
                >
                  <MicrophoneIcon />
                  Ghi âm
                </button>
              </div>
              <input
                type="file"
                hidden
                ref={picker}
                disabled={uploading || !uploadConfig}
                accept={(uploadConfig?.allowed_extensions ?? [])
                  .map((extension) => `.${extension.replace(/^\./, '')}`)
                  .join(',')}
                aria-label="Chọn file audio"
                onChange={(e) => {
                  const selected = e.target.files?.[0]
                  if (selected) choose(selected)
                  e.target.value = ''
                }}
              />
              {shownMode === 'record' && (!phone || recordingPending) && (
                <section
                  className={`recorder-panel ${recording && !record.pauseControl?.paused ? 'recording' : ''}`}
                  aria-label="Ghi âm"
                >
                  <span className="record-symbol">
                    <MicrophoneIcon size={27} />
                  </span>
                  <p className="recorder-time mono" aria-live="off">
                    {formatTime(record.elapsed)}
                  </p>
                  <p className="recorder-status" role="status">
                    {recorderMessage()}
                  </p>
                  {readFailed ? (
                    <div className="recorder-actions">
                      <button
                        className="button primary"
                        type="button"
                        disabled={record.overLimit && configuration.isFetching}
                        onClick={
                          record.overLimit
                            ? () => void configuration.refetch()
                            : record.stop
                        }
                      >
                        {record.overLimit
                          ? 'Cập nhật giới hạn'
                          : 'Thử lấy lại bản ghi'}
                      </button>
                      <button
                        className="button secondary"
                        type="button"
                        onClick={() => {
                          setError('')
                          record.cancel()
                        }}
                      >
                        Hủy bản ghi
                      </button>
                    </div>
                  ) : reading ? null : recording ? (
                    <div className="recorder-actions">
                      {record.pauseControl && (
                        <button
                          className="button secondary"
                          type="button"
                          disabled={record.pauseControl.changingPause}
                          onClick={record.pauseControl.togglePause}
                        >
                          {record.pauseControl.paused
                            ? 'Tiếp tục ghi'
                            : 'Tạm dừng'}
                        </button>
                      )}
                      <button
                        className="button primary record-toggle"
                        type="button"
                        onClick={record.stop}
                      >
                        <StopIcon weight="fill" />
                        Dừng ghi âm
                      </button>
                    </div>
                  ) : (
                    <button
                      className="button primary record-toggle"
                      type="button"
                      onClick={() => void record.start(consent)}
                      disabled={
                        !consent || requesting || uploading || !uploadConfig
                      }
                    >
                      <MicrophoneIcon />
                      {file ? 'Ghi lại' : 'Bắt đầu ghi âm'}
                    </button>
                  )}
                </section>
              )}
              {file && !recordingPending ? (
                <div className="selected-audio">
                  <div className="selected-file-heading">
                    <span className="file-audio-icon">
                      <FileAudioIcon size={26} />
                    </span>
                    <div>
                      <strong>{file.name}</strong>
                      <p>
                        {(file.size / 1024 / 1024).toFixed(1)} MB{' '}
                        {duration > 0 && `· ${formatTime(duration)}`}
                      </p>
                    </div>
                    <button
                      className="button secondary small"
                      type="button"
                      onClick={() => picker.current?.click()}
                      disabled={requesting || uploading}
                    >
                      Đổi file
                    </button>
                  </div>
                  <audio
                    key={previewUrl}
                    src={previewUrl}
                    controls
                    preload="metadata"
                    onLoadedMetadata={(e) => {
                      if (Number.isFinite(e.currentTarget.duration))
                        setDuration(e.currentTarget.duration)
                    }}
                    onError={() =>
                      setError(
                        'Không thể nghe thử file này trên trình duyệt. Hãy thử MP3 hoặc WAV.',
                      )
                    }
                  />
                  <p className="local-audio-note">
                    Nghe thử trên máy · chưa tải lên
                  </p>
                </div>
              ) : (
                !phone &&
                shownMode === 'upload' && (
                  <div
                    className={`dropzone ${dragging ? 'dragging' : ''}`}
                    onDragOver={(e) => {
                      e.preventDefault()
                      setDragging(true)
                    }}
                    onDragLeave={() => setDragging(false)}
                    onDrop={(e) => {
                      e.preventDefault()
                      setDragging(false)
                      const selected = e.dataTransfer.files[0]
                      if (selected) choose(selected)
                    }}
                  >
                    <span className="upload-symbol">
                      <UploadSimpleIcon size={27} />
                    </span>
                    <h2>Kéo file audio vào đây</h2>
                    <p>
                      {uploadConfig
                        ? `${uploadConfig.allowed_extensions.map((extension) => extension.replace(/^\./, '').toUpperCase()).join(', ')} · tối đa ${uploadConfig.max_upload_mb} MB`
                        : 'Đang tải định dạng và giới hạn…'}
                    </p>
                    <button
                      className="button secondary"
                      type="button"
                      disabled={uploading || !uploadConfig}
                      onClick={() => picker.current?.click()}
                    >
                      Chọn file trên máy
                    </button>
                  </div>
                )
              )}
            </div>
            <div className="create-settings">
              {!uploadConfig &&
                (configuration.isError ? (
                  <div>
                    <p className="form-error" role="alert">
                      Không tải được giới hạn upload. Hãy kiểm tra kết nối rồi
                      thử lại.
                    </p>
                    <button
                      className="button secondary small"
                      type="button"
                      onClick={() => void configuration.refetch()}
                      disabled={configuration.isFetching}
                    >
                      Thử tải lại cấu hình
                    </button>
                  </div>
                ) : (
                  <p role="status">Đang tải cấu hình upload…</p>
                ))}
              <label className="field">
                <span>Tên cuộc họp</span>
                <input
                  disabled={uploading}
                  value={title}
                  onChange={(e) => {
                    setTitle(e.target.value)
                    setDateError((current) =>
                      current?.invalid ? current : null,
                    )
                  }}
                  placeholder="Ví dụ: Họp kế hoạch sprint 42"
                  required
                  maxLength={200}
                />
              </label>
              {phone && (
                <div className="phone-language">
                  <strong>Ngôn ngữ</strong>
                  <div>
                    <SymbolIcon name="language" size={23} />
                    Tiếng Việt
                  </div>
                </div>
              )}
              <details className="advanced-options" ref={advancedOptions}>
                <summary>
                  Tùy chọn cuộc họp
                  <CaretDownIcon size={16} />
                </summary>
                <div className="advanced-fields">
                  <label className="field">
                    <span id="meeting-date-label">Ngày họp</span>
                    <input
                      type="date"
                      aria-labelledby="meeting-date-label"
                      aria-invalid={dateError?.invalid ?? false}
                      aria-describedby={
                        dateError ? 'meeting-date-error' : undefined
                      }
                      disabled={uploading}
                      value={date}
                      onChange={(e) => {
                        setDate(e.target.value)
                        setDateError(null)
                      }}
                      required
                    />
                    {dateError && (
                      <span
                        id="meeting-date-error"
                        className="form-error"
                        role="alert"
                      >
                        {dateError.message}
                      </span>
                    )}
                  </label>
                  <div className="field">
                    <span>Số người nói dự kiến</span>
                    <select
                      aria-label="Số người nói dự kiến"
                      disabled={uploading}
                      value={numSpeakers}
                      onChange={(e) => setNumSpeakers(e.target.value)}
                    >
                      <option value="">Tự động</option>
                      {Array.from({ length: 10 }, (_, index) => (
                        <option key={index} value={index + 1}>
                          {index + 1} người
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              </details>
              <label className="consent-check">
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(e) => setConsent(e.target.checked)}
                  required
                  disabled={sourceLocked}
                />
                <span>
                  Tôi xác nhận đã có sự đồng ý cần thiết của người tham gia để
                  tải bản ghi lên, kể cả khi chia sẻ cuộc họp cho người khác.
                </span>
              </label>
              <p className="privacy-description">
                Khi tạo cuộc họp, file audio được gửi lên máy chủ để xử lý.
              </p>
              {(error || durationError || record.error) && (
                <p className="form-error" role="alert">
                  {error || durationError || record.error}
                </p>
              )}
              <p
                role="status"
                aria-label="Trạng thái tải lên"
                className={
                  waitingForServer ? 'upload-busy-notice' : 'local-audio-note'
                }
              >
                {uploadStatus}
              </p>
              {uploading && (
                <div
                  role="progressbar"
                  aria-label="Tiến độ tải lên"
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={progress}
                  aria-valuetext={
                    waitingForServer ? 'Đang chờ máy chủ' : `${progress}%`
                  }
                >
                  {waitingForServer
                    ? 'Đang chờ máy chủ…'
                    : `Đang tải lên: ${progress}%`}
                </div>
              )}
            </div>
            {phone && !recordingPending && (
              <div className="phone-sources">
                <button
                  className={
                    file
                      ? 'button secondary phone-main-action'
                      : 'button primary phone-main-action'
                  }
                  type="button"
                  disabled={!consent || sourceLocked}
                  onClick={() => {
                    setMode('record')
                    void record.start(consent)
                  }}
                >
                  <SymbolIcon name="mic" />
                  {requesting
                    ? 'Đang chờ quyền micro…'
                    : file
                      ? 'Ghi lại'
                      : 'Bắt đầu ghi âm'}
                </button>
                {!file && (
                  <button
                    className="button secondary phone-main-action"
                    type="button"
                    disabled={sourceLocked}
                    onClick={() => picker.current?.click()}
                  >
                    <SymbolIcon name="upload" />
                    Tải tệp lên
                  </button>
                )}
              </div>
            )}
            <footer className="create-footer">
              <Link className="button secondary" to="/meetings">
                Hủy
              </Link>
              <button
                className="button primary"
                type="submit"
                disabled={
                  !file ||
                  !uploadConfig ||
                  !consent ||
                  !title.trim() ||
                  Boolean(durationError) ||
                  recordingPending ||
                  requesting ||
                  uploading
                }
              >
                {retryUpload ? 'Thử tải lại' : 'Tạo biên bản'}
                <ArrowRightIcon />
              </button>
              {uploading && (
                <button
                  className="button secondary"
                  type="button"
                  onClick={() => activeUpload.current?.abort()}
                >
                  Hủy tải lên
                </button>
              )}
            </footer>
          </form>
        </main>
      )}
    </>
  )
}
