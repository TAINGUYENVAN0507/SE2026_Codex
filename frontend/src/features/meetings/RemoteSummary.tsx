import { ReadOnlySummary } from './ReadOnlyNotes'
import { useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, isServiceBusy, serviceBusyMessage } from '../../api/errors'
import {
  getSummary,
  putSummary,
  retrySummary,
  type SummaryData,
} from '../../api/client'
import type { Meeting } from './model'
import { useJobQuery } from '../jobs/useJobQuery'
import { refreshJobResults } from './refreshJobResults'
import { EvidenceLinks } from './EvidenceLinks'
import { LoadingSkeleton } from '../../components/LoadingSkeleton'
import { Dialog } from '../../components/Dialog'
import { useUnsavedDraft } from './useUnsavedDraft'
import {
  SUMMARY_ITEMS_MAX_COUNT,
  SUMMARY_OVERVIEW_MAX_LENGTH,
  SUMMARY_POINT_TEXT_MAX_LENGTH,
} from './limits'

type Content = NonNullable<SummaryData['content']>

function editableContent(content: Content): Content {
  return {
    overview: content.overview,
    key_points: (content.key_points ?? []).map((point) => ({ ...point })),
    decisions: (content.decisions ?? []).map((point) => ({ ...point })),
  }
}

function EditableRemoteSummary({
  meeting,
  onSeek,
}: {
  meeting: Meeting
  onSeek: (seconds: number) => void
}) {
  const queryClient = useQueryClient()
  const [retryJobId, setRetryJobId] = useState<string | null>(null)
  const retryJob = useJobQuery(retryJobId ?? '')
  const refreshedJob = useRef<string | null>(null)
  const queryKey = ['summary', meeting.id]
  const query = useQuery({
    queryKey,
    queryFn: () => getSummary(meeting.id),
    refetchInterval: (current) =>
      !retryJobId && current.state.data?.status === 'pending' ? 5000 : false,
  })
  const [draft, setDraft] = useState<Content | null>(null)
  const [draftOriginal, setDraftOriginal] = useState<Content | null>(null)
  const [draftVersion, setDraftVersion] = useState<number | null>(null)
  const [conflictCurrent, setConflictCurrent] = useState<SummaryData | null>(
    null,
  )
  const [readingCurrent, setReadingCurrent] = useState(false)
  const [readError, setReadError] = useState('')
  const [error, setError] = useState('')
  const [busyAction, setBusyAction] = useState<'save' | 'retry' | null>(null)
  const [conflict, setConflict] = useState(false)
  const [saving, setSaving] = useState(false)
  const [retrying, setRetrying] = useState(false)
  const returnFocus = useRef<HTMLElement | null>(null)

  useUnsavedDraft(
    draft !== null && JSON.stringify(draft) !== JSON.stringify(draftOriginal),
  )

  const permanentJobError =
    retryJob.isError &&
    !(
      retryJob.error instanceof ApiError &&
      (retryJob.error.status === 503 || retryJob.error.code === 'NETWORK_ERROR')
    )
  const refetchSummary = query.refetch
  useEffect(() => {
    if (
      !retryJobId ||
      (!permanentJobError &&
        (!retryJob.data ||
          !['succeeded', 'failed', 'cancelled'].includes(
            retryJob.data.status,
          ))) ||
      refreshedJob.current === retryJobId
    )
      return
    refreshedJob.current = retryJobId
    // Chỉ đọc kết quả một lần khi chính job vừa tạo kết thúc.
    const release = () => {
      if (permanentJobError)
        setError(
          'Không thể tiếp tục theo dõi lượt xử lý này. Đã đọc lại tóm tắt hiện tại.',
        )
      setRetryJobId((current) => (current === retryJobId ? null : current))
    }
    const refresh = permanentJobError
      ? Promise.all([
          refetchSummary(),
          queryClient.invalidateQueries({ queryKey: ['meeting', meeting.id] }),
          queryClient.invalidateQueries({ queryKey: ['meetings'] }),
        ])
      : refreshJobResults(queryClient, meeting.id, retryJobId)
    void refresh.then(release, release)
  }, [
    retryJobId,
    retryJob.data,
    permanentJobError,
    refetchSummary,
    queryClient,
    meeting.id,
  ])

  async function followJob(id: string) {
    setRetryJobId(id)
    await queryClient.invalidateQueries({ queryKey: ['meeting', meeting.id] })
    await queryClient.invalidateQueries({ queryKey: ['meetings'] })
  }

  async function save() {
    if (!draft || !query.data) return
    const content = {
      ...draft,
      overview: draft.overview.trim(),
      key_points: (draft.key_points ?? []).map((point) => ({
        ...point,
        text: point.text.trim(),
      })),
      decisions: (draft.decisions ?? []).map((point) => ({
        ...point,
        text: point.text.trim(),
      })),
    }
    if (
      !content.overview ||
      content.overview.length > SUMMARY_OVERVIEW_MAX_LENGTH ||
      [...(content.key_points ?? []), ...(content.decisions ?? [])].some(
        (point) =>
          !point.text || point.text.length > SUMMARY_POINT_TEXT_MAX_LENGTH,
      )
    ) {
      setError('Tổng quan và mỗi ý cần có nội dung hợp lệ.')
      return
    }
    returnFocus.current =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null
    setBusyAction(null)
    setSaving(true)
    setError('')
    try {
      const saved = await putSummary(meeting.id, {
        content,
        version: draftVersion ?? query.data.version,
      })
      void queryClient.invalidateQueries({ queryKey: ['edits', meeting.id] })
      queryClient.setQueryData(queryKey, saved)
      setDraft(null)
    } catch (cause) {
      setBusyAction(isServiceBusy(cause) ? 'save' : null)
      if (cause instanceof ApiError && cause.code === 'VERSION_CONFLICT') {
        setConflictCurrent(null)
        setReadError('')
        setConflict(true)
      } else
        setError(
          isServiceBusy(cause)
            ? serviceBusyMessage(cause)
            : cause instanceof ApiError
              ? cause.message
              : 'Không thể lưu tóm tắt. Hãy thử lại.',
        )
    } finally {
      setSaving(false)
    }
  }

  if (retryJobId)
    return <LoadingSkeleton kind="summary" label="Đang tạo tóm tắt…" />
  if (query.isPending)
    return <LoadingSkeleton kind="summary" label="Đang tải tóm tắt…" />
  if (query.isError)
    return (
      <div role="alert">
        Không tải được tóm tắt.{' '}
        <button onClick={() => void query.refetch()}>Thử lại</button>
      </div>
    )

  const summary = query.data
  // API từ #56 trả failed; nhánh pending + summaryFailed giữ cho dữ liệu cũ.
  const failedSummary =
    summary.status === 'failed' ||
    (summary.status === 'pending' && meeting.summaryFailed)
  if (summary.status === 'pending' && !failedSummary)
    return (
      <>
        {error && <p role="alert">{error}</p>}
        <LoadingSkeleton kind="summary" label="Đang tạo tóm tắt…" />
      </>
    )
  if (summary.status !== 'ready' || !summary.content) {
    const descriptions: Record<string, string> = {
      pending: 'Đang tạo tóm tắt…',
      failed: 'Tạo tóm tắt thất bại.',
      insufficient_content: 'Nội dung cuộc họp chưa đủ để tạo tóm tắt.',
      disabled: 'Tính năng tóm tắt hiện chưa được bật.',
    }
    return (
      <div className="empty-state compact" role="status">
        <p>
          {descriptions[failedSummary ? 'failed' : summary.status] ??
            'Chưa có bản tóm tắt.'}
        </p>
        {failedSummary && (
          <button
            disabled={retrying}
            onClick={async () => {
              setBusyAction(null)
              setError('')
              setRetrying(true)
              try {
                const job = await retrySummary(meeting.id)
                queryClient.setQueryData(['job', job.id], job)
                await followJob(job.id)
              } catch (cause) {
                if (
                  cause instanceof ApiError &&
                  cause.status === 409 &&
                  cause.code === 'JOB_ALREADY_ACTIVE' &&
                  cause.details &&
                  !Array.isArray(cause.details)
                ) {
                  const job = cause.details.job
                  if (
                    job &&
                    typeof job === 'object' &&
                    'id' in job &&
                    typeof job.id === 'string' &&
                    job.id &&
                    'meeting_id' in job &&
                    job.meeting_id === meeting.id &&
                    'status' in job &&
                    typeof job.status === 'string' &&
                    ['queued', 'running', 'retry_scheduled'].includes(
                      job.status,
                    )
                  ) {
                    await followJob(job.id)
                    return
                  }
                }
                setBusyAction(isServiceBusy(cause) ? 'retry' : null)
                setError(
                  isServiceBusy(cause)
                    ? serviceBusyMessage(cause)
                    : cause instanceof ApiError
                      ? cause.message
                      : 'Không thể tạo lại tóm tắt.',
                )
              } finally {
                setRetrying(false)
              }
            }}
          >
            {busyAction === 'retry' ? 'Thử tạo lại tóm tắt' : 'Tạo lại tóm tắt'}
          </button>
        )}
        {error && <p role="alert">{error}</p>}
      </div>
    )
  }

  const content = draft ?? summary.content
  return (
    <>
      <div className="notes-status">
        <span>Bản tóm tắt · {summary.is_edited ? 'Đã sửa' : 'AI'}</span>
        {draft ? (
          <span>
            <button disabled={saving} onClick={() => setDraft(null)}>
              Hủy
            </button>{' '}
            <button disabled={saving} onClick={() => void save()}>
              {busyAction === 'save' ? 'Thử lưu tóm tắt lại' : 'Lưu'}
            </button>
          </span>
        ) : (
          <button
            className="button quiet small"
            onClick={() => {
              setDraft(editableContent(summary.content!))
              setDraftOriginal(editableContent(summary.content!))
              setDraftVersion(summary.version)
            }}
          >
            Chỉnh sửa
          </button>
        )}
      </div>
      {error && <p role="alert">{error}</p>}
      {conflict && (
        <Dialog
          title="Tóm tắt đã thay đổi"
          returnFocusRef={returnFocus}
          onClose={() => setConflict(false)}
        >
          <p>Tóm tắt đã thay đổi ở nơi khác. Chữ đang sửa vẫn được giữ.</p>
          <button
            disabled={readingCurrent}
            onClick={async () => {
              setReadingCurrent(true)
              setConflictCurrent(null)
              setReadError('')
              try {
                setConflictCurrent(await getSummary(meeting.id))
              } catch {
                setReadError(
                  'Không tải được bản mới. Bản nháp vẫn được giữ; hãy thử lại.',
                )
              } finally {
                setReadingCurrent(false)
              }
            }}
          >
            Xem bản mới
          </button>
          {readError && <p role="alert">{readError}</p>}
          {conflictCurrent?.content && (
            <section aria-label="Bản tóm tắt hiện tại">
              <p>
                Phiên bản {conflictCurrent.version}. Đối chiếu bản mới với chữ
                đang sửa trước khi tiếp tục.
              </p>
              <p>{conflictCurrent.content.overview}</p>
              {[
                ...(conflictCurrent.content.key_points ?? []),
                ...(conflictCurrent.content.decisions ?? []),
              ].map((point, index) => (
                <p key={index}>{point.text}</p>
              ))}
              <p>
                Tiếp tục giữ nguyên bản nháp. Chỉ khi bấm Lưu sau đó, bản nháp
                mới thay bản hiện tại.
              </p>
              <button
                onClick={() => {
                  setDraftVersion(conflictCurrent.version)
                  setConflict(false)
                }}
              >
                Tiếp tục với bản nháp
              </button>
            </section>
          )}
          <button onClick={() => setConflict(false)}>Để sau</button>
        </Dialog>
      )}
      <section className="note-section">
        <h2>Tổng quan</h2>
        {draft ? (
          <textarea
            disabled={saving}
            aria-label="Chỉnh sửa tổng quan"
            maxLength={SUMMARY_OVERVIEW_MAX_LENGTH}
            className="summary-editor"
            value={content.overview}
            onChange={(event) =>
              setDraft({ ...draft, overview: event.target.value })
            }
          />
        ) : (
          <p>{content.overview}</p>
        )}
      </section>
      {(['key_points', 'decisions'] as const).map((field) => (
        <section className="note-section" key={field}>
          <h2>{field === 'key_points' ? 'Ý chính' : 'Quyết định'}</h2>
          {(content[field] ?? []).map((point, index) => (
            <div className="decision" key={`${field}-${index}`}>
              {draft ? (
                <>
                  <input
                    disabled={saving}
                    aria-label={`${field === 'key_points' ? 'Ý chính' : 'Quyết định'} ${index + 1}`}
                    maxLength={SUMMARY_POINT_TEXT_MAX_LENGTH}
                    value={point.text}
                    onChange={(event) =>
                      setDraft({
                        ...draft,
                        [field]: (draft[field] ?? []).map((item, at) =>
                          at === index
                            ? { ...item, text: event.target.value }
                            : item,
                        ),
                      })
                    }
                  />
                  <button
                    disabled={saving}
                    aria-label={`Xóa ${field} ${index + 1}`}
                    onClick={() =>
                      setDraft({
                        ...draft,
                        [field]: (draft[field] ?? []).filter(
                          (_, at) => at !== index,
                        ),
                      })
                    }
                  >
                    Xóa
                  </button>
                </>
              ) : (
                <p>
                  {point.text}{' '}
                  <EvidenceLinks
                    ids={point.evidence_segment_ids}
                    segments={meeting.segments}
                    onSeek={onSeek}
                  />
                </p>
              )}
            </div>
          ))}
          {draft && (
            <>
              <button
                disabled={
                  saving ||
                  (draft[field] ?? []).length >= SUMMARY_ITEMS_MAX_COUNT
                }
                aria-describedby={
                  (draft[field] ?? []).length >= SUMMARY_ITEMS_MAX_COUNT
                    ? `summary-${field}-limit`
                    : undefined
                }
                onClick={() =>
                  setDraft((current) => {
                    if (
                      !current ||
                      (current[field] ?? []).length >= SUMMARY_ITEMS_MAX_COUNT
                    )
                      return current
                    return {
                      ...current,
                      [field]: [
                        ...(current[field] ?? []),
                        { text: '', evidence_segment_ids: [] },
                      ],
                    }
                  })
                }
              >
                Thêm {field === 'key_points' ? 'ý chính' : 'quyết định'}
              </button>
              {(draft[field] ?? []).length >= SUMMARY_ITEMS_MAX_COUNT && (
                <p
                  id={`summary-${field}-limit`}
                  className="muted"
                  role="status"
                >
                  Đã đạt giới hạn {SUMMARY_ITEMS_MAX_COUNT}{' '}
                  {field === 'key_points' ? 'ý chính' : 'quyết định'}. Xóa bớt
                  mục để thêm mới.
                </p>
              )}
            </>
          )}
        </section>
      ))}
    </>
  )
}

export function RemoteSummary(props: {
  meeting: Meeting
  onSeek: (seconds: number) => void
  readOnly?: boolean
}) {
  return props.readOnly ? (
    <ReadOnlySummary meeting={props.meeting} onSeek={props.onSeek} />
  ) : (
    <EditableRemoteSummary {...props} />
  )
}
