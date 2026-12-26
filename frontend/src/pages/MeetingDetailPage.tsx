import { PhoneHeader, SymbolIcon } from '../components/PhoneUI'
import { usePhone } from '../components/usePhone'
import { dayLabel } from '../features/meetings/dateTime'
import { formatTime as durationText } from '../features/meetings/model'
import { useMeetingAccessLoss } from '../features/sharing/useMeetingAccessLoss'
import { ShareMeetingButton } from '../features/sharing/ShareMeetingButton'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ArrowLeftIcon } from '@phosphor-icons/react/dist/csr/ArrowLeft'
import { CheckIcon } from '@phosphor-icons/react/dist/csr/Check'
import { ClockIcon } from '@phosphor-icons/react/dist/csr/Clock'
import { PencilSimpleIcon } from '@phosphor-icons/react/dist/csr/PencilSimple'
import { UsersIcon } from '@phosphor-icons/react/dist/csr/Users'
import { Link, useParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, isServiceBusy, serviceBusyMessage } from '../api/errors'
import {
  getMeeting,
  getTranscript,
  patchMeeting,
  type MeetingDetail,
  type TranscriptData,
} from '../api/client'
import { DeleteMeetingButton } from '../features/meetings/DeleteMeetingButton'
import { RemoteAudioPlayer } from '../features/audio/RemoteAudioPlayer'
import { AudioPlayer, type PlayerHandle } from '../features/audio/AudioPlayer'
import { validateAudio } from '../features/audio/validation'
import { useMeetings } from '../features/meetings/DemoStore'
import { formatDate, type Meeting } from '../features/meetings/model'
import { ExportMenu } from '../features/export/ExportMenu'
import { Transcript } from '../features/meetings/Transcript'
import { NotesPanel, type NotesTab } from '../features/meetings/NotesPanel'
import { useActiveSegment } from '../features/meetings/useActiveSegment'
import { useTranscriptQuery } from '../features/meetings/useTranscriptQuery'
import { apiMeetingToView } from '../features/meetings/apiModel'
import { DEMO_ID } from '../features/meetings/model'
import { NotFoundPage } from './NotFoundPage'
import { LoadingSkeleton } from '../components/LoadingSkeleton'
import { JobStatusCard } from '../features/jobs/JobStatusCard'
import { refreshJobResults } from '../features/meetings/refreshJobResults'

export function MeetingDetailPage() {
  const { meetingId } = useParams()
  if (
    meetingId !== DEMO_ID &&
    !/^[0-9a-f]{8}-[0-9a-f-]{27,}$/i.test(meetingId || '')
  )
    return <NotFoundPage meeting />
  if (meetingId && meetingId !== DEMO_ID)
    return <RemoteMeetingDetail meetingId={meetingId} />
  return <DemoMeetingDetail meetingId={meetingId} />
}

function RemoteMeetingDetail({ meetingId }: { meetingId: string }) {
  const accessLost = useMeetingAccessLoss(meetingId)
  const queryClient = useQueryClient()
  const meetingQuery = useQuery({
    queryKey: ['meeting', meetingId],
    enabled: !accessLost,
    queryFn: () => getMeeting(meetingId),
    refetchInterval: (query) =>
      query.state.data?.access === 'viewer'
        ? 5000
        : query.state.data &&
            (['queued', 'processing'].includes(query.state.data.status) ||
              ['queued', 'running', 'retry_scheduled'].includes(
                query.state.data.latest_job?.status ?? '',
              ))
          ? 2_000
          : false,
  })
  const transcriptQuery = useTranscriptQuery(meetingId, !accessLost)
  const observedJob = useRef<{ meetingId: string; id: string } | null>(null)
  const job = meetingQuery.data?.latest_job
  useEffect(() => {
    if (job && ['queued', 'running', 'retry_scheduled'].includes(job.status)) {
      observedJob.current = { meetingId, id: job.id }
    } else if (
      job &&
      observedJob.current?.meetingId === meetingId &&
      observedJob.current.id === job.id
    ) {
      observedJob.current = null
      void refreshJobResults(queryClient, meetingId, job.id)
    }
  }, [job, meetingId, queryClient])
  if (accessLost) return <NotFoundPage meeting />
  if (meetingQuery.isPending || transcriptQuery.isPending)
    return (
      <main className="loading-detail">
        <LoadingSkeleton
          kind="transcript"
          label="Đang tải cuộc họp và transcript…"
        />
      </main>
    )
  if (meetingQuery.isError || transcriptQuery.isError) {
    const error = meetingQuery.error || transcriptQuery.error
    if (
      error instanceof ApiError &&
      (error.status === 404 || error.code === 'MEETING_NOT_FOUND')
    )
      return <NotFoundPage meeting />
    return (
      <main className="missing-meeting">
        <div role="alert">
          <h1>Không tải được cuộc họp</h1>
          <p>
            {error instanceof ApiError
              ? error.message
              : 'Hãy thử tải lại trang.'}
          </p>
        </div>
        <button
          className="button secondary"
          disabled={meetingQuery.isFetching || transcriptQuery.isFetching}
          onClick={() => {
            void meetingQuery.refetch()
            void transcriptQuery.refetch()
          }}
        >
          Thử lại
        </button>
        <Link to="/meetings">Về danh sách cuộc họp</Link>
      </main>
    )
  }
  const current = meetingQuery.data
  return (
    <RemoteMeetingContent
      key={meetingId}
      transcript={transcriptQuery.data}
      meeting={apiMeetingToView(meetingQuery.data, transcriptQuery.data)}
      pending={transcriptQuery.data.status === 'pending'}
      ready={transcriptQuery.data.status === 'ready'}
      audioInfo={meetingQuery.data.audio}
      onRename={async (title, version) => {
        const saved = await patchMeeting(meetingId, {
          title,
          version: version ?? current.version,
        })
        queryClient.setQueryData(['meeting', meetingId], saved)
        void queryClient.invalidateQueries({ queryKey: ['meetings'] })
        return saved.title
      }}
      jobId={
        meetingQuery.data.latest_job_id || meetingQuery.data.latest_job?.id
      }
    />
  )
}

function RemoteMeetingContent({
  meeting: initial,
  transcript,
  pending,
  ready,
  jobId,
  audioInfo,
  onRename,
}: {
  onRename: (title: string, version?: number) => Promise<string>
  meeting: Meeting
  transcript: TranscriptData
  pending: boolean
  ready: boolean
  jobId?: string
  audioInfo: MeetingDetail['audio']
}) {
  const queryClient = useQueryClient()
  const [local, setLocal] = useState({ source: transcript, value: initial })
  const edited = local.source === transcript ? local.value : initial
  const meeting = {
    ...initial,
    segments: edited.segments,
    speakers: edited.speakers,
  }
  return (
    <Detail
      meeting={meeting}
      pending={pending}
      transcriptReady={ready}
      onUpdate={(transform) =>
        setLocal((current) => ({
          source: transcript,
          value: transform(
            current.source === transcript
              ? {
                  ...initial,
                  segments: current.value.segments,
                  speakers: current.value.speakers,
                }
              : initial,
          ),
        }))
      }
      onRename={onRename}
      remote
      onEditsSaved={() =>
        void queryClient.invalidateQueries({ queryKey: ['edits', meeting.id] })
      }
      onJobActive={() => {
        void queryClient.invalidateQueries({
          queryKey: ['meeting', meeting.id],
        })
      }}
      onReloadTranscript={async () => {
        // Chỉ thay snapshot khi đọc thành công; lỗi không được unmount editor cũ.
        const current = await getTranscript(meeting.id)
        queryClient.setQueryData(['transcript', meeting.id], current)
      }}
      jobId={jobId}
      audioInfo={audioInfo}
    />
  )
}

function DemoMeetingDetail({ meetingId }: { meetingId?: string }) {
  const { meetings, update } = useMeetings()
  const meeting = meetings.find((m) => m.id === meetingId)
  if (!meeting)
    return (
      <main className="missing-meeting">
        <h1>Không tìm thấy cuộc họp</h1>
        <p>Cuộc họp chưa tồn tại hoặc dữ liệu phiên trước đã được làm mới.</p>
        <Link className="button primary" to="/meetings">
          Về danh sách cuộc họp
        </Link>
      </main>
    )
  return (
    <Detail
      key={meeting.id}
      meeting={meeting}
      onUpdate={(f) => update(meeting.id, f)}
    />
  )
}

function Detail({
  meeting,
  onUpdate,
  onRename,
  onEditsSaved,
  pending = false,
  remote = false,
  transcriptReady = meeting.status === 'ready',
  jobId,
  audioInfo,
  onReloadTranscript,
  onJobActive,
}: {
  meeting: Meeting
  onReloadTranscript?: () => Promise<void>
  onJobActive?: () => void
  onRename?: (title: string, version?: number) => Promise<string>
  onEditsSaved?: () => void
  onUpdate: (f: (m: Meeting) => Meeting) => void
  pending?: boolean
  remote?: boolean
  transcriptReady?: boolean
  jobId?: string
  audioInfo?: MeetingDetail['audio']
}) {
  const readOnly = meeting.access === 'viewer'
  const [localFile, setLocalFile] = useState<File>()
  const [position, setPosition] = useState(
    remote ? 0 : Math.max(0, Math.min(255, meeting.duration)),
  )
  const [side, setSide] = useState<NotesTab>('summary')
  const phone = usePhone()
  const [mobile, setMobile] = useState<'transcript' | NotesTab>(
    phone && meeting.status === 'ready' ? 'summary' : 'transcript',
  )
  const [tools, setTools] = useState(false)
  const [message, setMessage] = useState('')
  const [rename, setRename] = useState(false)
  const [renameError, setRenameError] = useState('')
  const [savingTitle, setSavingTitle] = useState(false)
  const titleRequest = useRef(false)
  const [title, setTitle] = useState(meeting.title)
  const titleVersion = useRef(meeting.version)
  const player = useRef<PlayerHandle>(null)
  const onPosition = useCallback((value: number) => setPosition(value), [])
  const timedSegments = useMemo(
    () =>
      meeting.segments.map((segment) => ({
        ...segment,
        start_sec: segment.start,
        end_sec: segment.end,
      })),
    [meeting.segments],
  )
  const active = useActiveSegment(timedSegments, position)
  const name = active
    ? (meeting.speakers.find((s) => s.id === active.speakerId)?.name ??
      'Chưa xác định')
    : undefined
  const seek = (seconds: number) => {
    player.current?.seek(seconds)
    setMobile('transcript')
  }
  async function saveTitle() {
    const next = title.trim()
    if (!next || titleRequest.current) return
    const previous = meeting.title
    titleRequest.current = true
    setSavingTitle(true)
    setRenameError('')
    onUpdate((m) => ({ ...m, title: next }))
    try {
      const savedTitle = onRename
        ? await onRename(next, titleVersion.current)
        : next
      onUpdate((m) => ({ ...m, title: savedTitle }))
      setRename(false)
    } catch (cause) {
      onUpdate((m) => ({ ...m, title: previous }))
      setRenameError(
        isServiceBusy(cause)
          ? serviceBusyMessage(cause)
          : cause instanceof ApiError
            ? cause.message
            : 'Không thể lưu tên cuộc họp. Hãy thử lại.',
      )
    } finally {
      titleRequest.current = false
      setSavingTitle(false)
    }
  }
  return (
    <main className="detail-page" data-tools={tools}>
      {phone && (
        <PhoneHeader
          title="Biên bản"
          action={
            <Link
              to="/messages"
              state={
                remote && !readOnly ? { meetingId: meeting.id } : undefined
              }
              aria-label="Tin nhắn"
              className="round-action"
            >
              <SymbolIcon name="forum" />
            </Link>
          }
        />
      )}

      <header className="detail-header">
        <div className="breadcrumbs">
          <Link to="/meetings">
            <ArrowLeftIcon />
            Cuộc họp
          </Link>
          <span>/</span>
          <strong>{meeting.title}</strong>
        </div>
        <div className="meeting-intro">
          <div className="meeting-title-row">
            {rename ? (
              <form
                className="rename-form"
                onSubmit={(e) => {
                  e.preventDefault()
                  void saveTitle()
                }}
              >
                <input
                  aria-label="Tên cuộc họp"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  maxLength={200}
                  disabled={savingTitle}
                  aria-invalid={!!renameError}
                  aria-describedby={renameError ? 'rename-error' : undefined}
                  autoFocus
                  required
                  onKeyDown={(e) => {
                    if (e.key === 'Escape' && !savingTitle) setRename(false)
                  }}
                />
                <button
                  className="icon-button"
                  aria-label="Lưu tên cuộc họp"
                  disabled={savingTitle}
                >
                  <CheckIcon />
                </button>
                <button
                  className="button quiet small"
                  type="button"
                  disabled={savingTitle}
                  onClick={() => setRename(false)}
                >
                  Hủy
                </button>
                {savingTitle && <span role="status">Đang lưu tên…</span>}
                {renameError && (
                  <p id="rename-error" className="form-error" role="alert">
                    {renameError}
                  </p>
                )}
              </form>
            ) : (
              <div className="editable-title">
                <h1>{meeting.title}</h1>
                {!readOnly && (
                  <button
                    className="icon-button"
                    aria-label="Đổi tên cuộc họp"
                    onClick={() => {
                      setTitle(meeting.title)
                      titleVersion.current = meeting.version
                      setRenameError('')
                      setRename(true)
                    }}
                  >
                    <PencilSimpleIcon size={17} />
                  </button>
                )}
              </div>
            )}
            <span className={`status-label ${meeting.status}`}>
              <i />
              {
                {
                  ready: 'Đã xử lý',
                  processing: 'Đang xử lý',
                  failed: 'Xử lý lỗi',
                  pending: 'Chờ xử lý',
                }[meeting.status]
              }
            </span>
          </div>
          {phone ? (
            <div className="phone-meta">
              {dayLabel(meeting.date)} · {meeting.time} ·{' '}
              {durationText(meeting.duration)}
              {meeting.speakers.length > 0 &&
                ' · ' + meeting.speakers.length + ' người'}
            </div>
          ) : (
            <div className="meeting-meta">
              <span>
                <ClockIcon />
                {formatDate(meeting.date)} · {meeting.time}
              </span>
              <span>
                {meeting.duration > 0
                  ? meeting.duration < 60
                    ? `${Math.round(meeting.duration)} giây`
                    : `${Math.floor(meeting.duration / 60)} phút`
                  : 'Chưa rõ thời lượng'}
              </span>
              <span>
                <UsersIcon />
                {meeting.speakers.length || 'Chưa xác định'} người nói
              </span>
              <span>Tiếng Việt</span>
            </div>
          )}
          {phone && (
            <button
              className="meeting-tools"
              aria-expanded={tools}
              aria-label="Tùy chọn cuộc họp"
              onClick={() => setTools(!tools)}
            >
              <SymbolIcon name="more" />
            </button>
          )}
        </div>
        <div className="detail-actions">
          {phone && !readOnly && (
            <button
              className="button secondary"
              onClick={() => {
                setMobile('history')
                setSide('history')
              }}
            >
              Lịch sử
            </button>
          )}
          {remote && !readOnly && <ShareMeetingButton meetingId={meeting.id} />}
          {remote && !readOnly && (
            <DeleteMeetingButton meetingId={meeting.id} jobId={jobId} />
          )}
          <ExportMenu
            key={meeting.access}
            meetingId={meeting.id}
            ready={transcriptReady && meeting.status !== 'processing'}
            readOnly={readOnly}
          />
        </div>
      </header>
      {readOnly && (
        <p className="shared-notice" role="status">
          Được chia sẻ bởi {meeting.ownerName || 'chủ cuộc họp'} · Chỉ xem
        </p>
      )}
      {jobId && (
        <JobStatusCard
          jobId={jobId}
          detailsHref={`/meetings/${meeting.id}/processing`}
        />
      )}
      {remote && audioInfo ? (
        <RemoteAudioPlayer
          allowFileSelection={!readOnly}
          key={meeting.id}
          audioInfo={audioInfo}
          meetingId={meeting.id}
          preview={import.meta.env.DEV && import.meta.env.VITE_API_MOCK !== '0'}
          duration={meeting.duration}
          speaker={name}
          onPosition={onPosition}
          ref={player}
          onFile={(f) => {
            const error = validateAudio(f)
            if (error) setMessage(error)
            else setLocalFile(f)
          }}
          file={localFile}
        />
      ) : (
        <AudioPlayer
          key={`${localFile?.name || 'demo'}-${localFile?.lastModified || 0}`}
          file={localFile}
          duration={meeting.duration}
          speaker={name}
          onPosition={onPosition}
          ref={player}
          onFile={(f) => {
            const error = validateAudio(f)
            if (error) setMessage(error)
            else {
              setLocalFile(f)
              setMessage('Đã chọn audio. Transcript vẫn là dữ liệu mẫu.')
            }
          }}
        />
      )}
      {message && (
        <div className="detail-notice" role="status">
          {message}
          <button className="button quiet small" onClick={() => setMessage('')}>
            Đóng
          </button>
        </div>
      )}
      {!remote && meeting.status !== 'ready' && (
        <div className="detail-notice" role="status">
          {
            {
              pending:
                'Bản ghi đã được giữ trong phiên này. Hệ thống chưa kết nối backend để xử lý AI.',
              processing:
                'Trạng thái xử lý minh họa. Job thật sẽ được kết nối khi backend sẵn sàng.',
              failed:
                'Bản ghi mẫu gặp lỗi âm thanh. Bạn có thể tạo cuộc họp mới bằng một file khác.',
              ready: '',
            }[meeting.status]
          }
        </div>
      )}
      <nav className="mobile-detail-tabs" aria-label="Nội dung cuộc họp">
        {(phone
          ? (['summary', 'transcript', 'tasks'] as const)
          : (['transcript', 'summary', 'tasks', 'history'] as const)
        )
          .filter((t) => !readOnly || t !== 'history')
          .map((t) => (
            <button
              key={t}
              className={mobile === t ? 'selected' : ''}
              aria-pressed={mobile === t}
              onClick={() => {
                setMobile(t)
                if (t !== 'transcript') setSide(t)
              }}
            >
              {
                {
                  transcript: phone ? 'Bản chép' : 'Transcript',
                  summary: 'Tóm tắt',
                  tasks: phone ? 'Việc cần làm' : 'Công việc',
                  history: 'Lịch sử',
                }[t]
              }
            </button>
          ))}
      </nav>
      <div className="meeting-workspace" data-mobile={mobile}>
        <Transcript
          key={`transcript-${meeting.access}`}
          readOnly={readOnly}
          onSaved={onEditsSaved}
          meeting={meeting}
          pending={pending}
          transcriptReady={transcriptReady}
          position={position}
          onSeek={seek}
          onUpdate={onUpdate}
          onReloadTranscript={onReloadTranscript}
          onJobActive={onJobActive}
        />
        <NotesPanel
          key={`notes-${meeting.access}`}
          meeting={meeting}
          tab={side}
          setTab={(t) => {
            setSide(t)
            if (phone) setMobile(t)
          }}
          onSeek={seek}
          onUpdate={onUpdate}
          remote={remote}
        />
      </div>
    </main>
  )
}
