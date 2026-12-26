import { usePhone } from '../components/usePhone'
import { SymbolIcon, Wave } from '../components/PhoneUI'
import { dayLabel } from '../features/meetings/dateTime'
import { formatTime } from '../features/meetings/model'
import { meetingDay, meetingClock } from '../features/meetings/dateTime'
import { LoadingSkeleton } from '../components/LoadingSkeleton'
import { ArrowUpRightIcon } from '@phosphor-icons/react/dist/csr/ArrowUpRight'
import { FileTextIcon } from '@phosphor-icons/react/dist/csr/FileText'
import { MagnifyingGlassIcon } from '@phosphor-icons/react/dist/csr/MagnifyingGlass'
import { SlidersHorizontalIcon } from '@phosphor-icons/react/dist/csr/SlidersHorizontal'
import { PlusIcon } from '@phosphor-icons/react/dist/csr/Plus'
import { SpinnerGapIcon } from '@phosphor-icons/react/dist/csr/SpinnerGap'
import { WarningCircleIcon } from '@phosphor-icons/react/dist/csr/WarningCircle'
import { Fragment, useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Topbar } from '../components/Topbar'
import { ApiError } from '../api/errors'
import type { MeetingDetail } from '../api/client'
import { isActiveJob } from '../features/meetings/jobStatus'
import { useMeetingsQuery } from '../features/meetings/useMeetingsQuery'
import { useListAnnouncement } from '../features/meetings/useListAnnouncement'
import { formatDate } from '../features/meetings/model'
import { MEETING_SEARCH_MAX_LENGTH } from '../features/meetings/limits'

type Status = MeetingDetail['status']
const filters: { id: Status | 'all'; label: string }[] = [
  { id: 'all', label: 'Tất cả' },
  { id: 'ready', label: 'Hoàn thành' },
  { id: 'processing', label: 'Đang xử lý' },
  { id: 'queued', label: 'Chờ xử lý' },
  { id: 'partial', label: 'Một phần' },
  { id: 'failed', label: 'Có lỗi' },
]

export function MeetingListPage() {
  const compact = usePhone()
  const [filter, setFilter] = useState<Status | 'all'>('all')
  const [params, setParams] = useSearchParams()
  const scope =
    params.get('scope') === 'shared'
      ? 'shared'
      : compact && params.get('scope') !== 'owned'
        ? 'all'
        : 'owned'
  const [paging, setPaging] = useState({ scope, page: 1 })
  const page = paging.scope === scope ? paging.page : 1
  const setPage = useCallback(
    (value: number) => setPaging({ scope, page: value }),
    [scope],
  )
  const [query, setQuery] = useState('')
  function changeFilter(value: Status | 'all') {
    setFilter(value)
    setPage(1)
  }
  const [search, setSearch] = useState('')
  useEffect(() => {
    const text = query.trim()
    if (text === search) return
    const timer = window.setTimeout(() => {
      setSearch(text)
      setPage(1)
    }, 300)
    return () => window.clearTimeout(timer)
  }, [query, search, setPage])
  const meetingsQuery = useMeetingsQuery({
    page,
    status: filter === 'all' ? undefined : filter,
    q: search,
    scope,
  })
  const announcement = useListAnnouncement(
    meetingsQuery.data,
    `${scope}:${page}:${filter}:${search}`,
    meetingsQuery.isPlaceholderData,
  )
  const meetings = meetingsQuery.data?.items ?? []
  const lastPage = Math.max(
    1,
    Math.ceil(
      (meetingsQuery.data?.total ?? 0) / (meetingsQuery.data?.page_size ?? 10),
    ),
  )
  // FE-04: dữ liệu có thể bị xóa ở tab khác; chỉnh trang trước khi hiện empty state.
  if (
    meetingsQuery.isSuccess &&
    !meetingsQuery.isPlaceholderData &&
    !meetings.length &&
    page > lastPage
  ) {
    setPage(lastPage)
  }
  return (
    <>
      <Topbar />
      <main className="list-page">
        <p
          className={
            meetingsQuery.isPlaceholderData ? 'list-loading' : 'sr-only'
          }
          aria-label={
            meetingsQuery.isPending ? 'Đang tải danh sách cuộc họp…' : undefined
          }
          role="status"
          aria-live="polite"
          aria-atomic="true"
        >
          {meetingsQuery.isPending
            ? 'Đang tải danh sách cuộc họp…'
            : meetingsQuery.isPlaceholderData
              ? `Đang tải trang ${page}…`
              : announcement}
        </p>
        <div className="page-heading">
          <div className="title-line">
            <h1>Cuộc họp</h1>
            {meetingsQuery.isSuccess && (
              <span className="total-count">
                {meetingsQuery.data.total} cuộc họp
              </span>
            )}
          </div>
          {(compact || scope === 'owned') && (
            <Link className="button primary" to="/meetings/new">
              {compact ? (
                <>
                  <SymbolIcon name="add" size={28} />
                  <span className="sr-only">Cuộc họp mới</span>
                </>
              ) : (
                <>
                  <PlusIcon /> Cuộc họp mới
                </>
              )}
            </Link>
          )}
        </div>
        <div className="scope-tabs" role="group" aria-label="Nguồn cuộc họp">
          {(compact
            ? (['all', 'owned', 'shared'] as const)
            : (['owned', 'shared'] as const)
          ).map((value) => (
            <button
              key={value}
              aria-pressed={scope === value}
              onClick={() => {
                setParams((previous) => {
                  const next = new URLSearchParams(previous)
                  next.set('scope', value)
                  return next
                })
                setPaging({ scope: value, page: 1 })
              }}
            >
              {value === 'all'
                ? 'Tất cả'
                : value === 'owned'
                  ? 'Của tôi'
                  : compact
                    ? 'Được chia sẻ'
                    : 'Được chia sẻ với tôi'}
            </button>
          ))}
        </div>
        <div className="list-toolbar">
          {!compact && (
            <div
              className="filter-tabs"
              role="group"
              aria-label="Lọc trạng thái"
            >
              {filters.map((f) => (
                <button
                  key={f.id}
                  className={filter === f.id ? 'selected' : ''}
                  aria-pressed={filter === f.id}
                  onClick={() => changeFilter(f.id)}
                >
                  {f.label}
                  <span>
                    {f.id === filter && meetingsQuery.isSuccess
                      ? meetingsQuery.data.total
                      : ''}
                  </span>
                </button>
              ))}
            </div>
          )}
          <label className="search-input">
            {compact ? <SymbolIcon name="search" /> : <MagnifyingGlassIcon />}
            <input
              value={query}
              maxLength={MEETING_SEARCH_MAX_LENGTH}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={
                compact ? 'Tìm cuộc họp…' : 'Tìm theo tiêu đề cuộc họp…'
              }
              aria-label="Tìm cuộc họp"
            />
          </label>
          {compact && query && (
            <button
              className="clear-search"
              aria-label="Xóa tìm kiếm"
              onClick={() => setQuery('')}
            >
              <SymbolIcon name="cancel" size={20} />
            </button>
          )}
          {compact && (
            <label className="status-picker" data-filter={filter}>
              <SlidersHorizontalIcon size={19} aria-hidden="true" />
              <select
                aria-label="Lọc trạng thái"
                value={filter}
                onChange={(event) =>
                  changeFilter(event.target.value as Status | 'all')
                }
              >
                {filters.map(({ id, label }) => (
                  <option key={id} value={id}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        <div
          className="meeting-table"
          aria-busy={meetingsQuery.isPlaceholderData}
        >
          <div className="table-head" aria-hidden="true">
            <span>TIÊU ĐỀ CUỘC HỌP</span>
            <span>NGÀY TẠO</span>
            <span>THỜI LƯỢNG</span>
            <span>NGƯỜI NÓI</span>
            <span>TRẠNG THÁI</span>
            <span />
          </div>
          {meetingsQuery.isPending && (
            <LoadingSkeleton
              announce={false}
              kind="list"
              label="Đang tải danh sách cuộc họp…"
            />
          )}
          {meetingsQuery.isError && (
            <div className="empty-state" role="alert">
              <h2>Không tải được cuộc họp</h2>
              <p>
                {meetingsQuery.error instanceof ApiError
                  ? meetingsQuery.error.message
                  : 'Đã xảy ra lỗi. Hãy thử lại.'}
              </p>
              <button
                className="button secondary"
                onClick={() => void meetingsQuery.refetch()}
              >
                Thử lại
              </button>
            </div>
          )}
          {meetings.map((m, index) => {
            // Giữ thứ tự phân trang của API, gom theo ngày tạo ở múi giờ Việt Nam.
            const day = meetingDay(m.created_at)
            const startsDay =
              compact &&
              (!index || meetingDay(meetings[index - 1].created_at) !== day)
            const rerunning =
              (m.status === 'ready' || m.status === 'partial') &&
              isActiveJob(m.latest_job_status)
            const content = compact ? (
              <>
                <span className="library-copy">
                  <strong>{m.title}</strong>
                  <small>
                    {meetingClock(m.created_at)} ·{' '}
                    {rerunning
                      ? 'Đang xử lý lại'
                      : m.status === 'ready'
                        ? m.owner_name && m.access === 'viewer'
                          ? m.owner_name
                          : m.source === 'recording'
                            ? 'Ghi âm'
                            : 'Tệp tải lên'
                        : filters.find((f) => f.id === m.status)?.label}
                  </small>
                </span>
                <span className="library-wave">
                  <Wave phase={index + 1} />
                  <small>
                    {m.duration_sec == null ? '—' : formatTime(m.duration_sec)}
                  </small>
                </span>
                <SymbolIcon name="next" size={19} />
              </>
            ) : (
              <>
                <span className="meeting-name">
                  {m.status === 'failed' ? (
                    <WarningCircleIcon className="error-color" />
                  ) : m.status === 'processing' ? (
                    <SpinnerGapIcon className="accent-color" />
                  ) : (
                    <FileTextIcon />
                  )}
                  <span>
                    <strong>{m.title}</strong>
                    {scope === 'shared' && (
                      <small>
                        Chia sẻ bởi {m.owner_name || 'Chủ cuộc họp'}
                      </small>
                    )}
                  </span>
                </span>
                <span className="meeting-date">
                  {(!compact || (m.meeting_date && m.meeting_date !== day)) &&
                    formatDate(m.meeting_date || day)}
                  <small>{meetingClock(m.created_at)}</small>
                </span>
                <span className="meeting-duration mono">
                  {m.duration_sec == null
                    ? '—'
                    : m.duration_sec < 60
                      ? `${Math.round(m.duration_sec)} giây`
                      : `${Math.floor(m.duration_sec / 60)} phút`}
                </span>
                {/* Số người nói phát hiện được khi transcript đã xong; trước đó là số dự kiến. */}
                <span
                  className="speaker-avatars"
                  title={
                    m.speaker_count == null && m.num_speakers_hint != null
                      ? 'Số người nói dự kiến (chưa xử lý xong)'
                      : undefined
                  }
                >
                  {m.speaker_count ?? m.num_speakers_hint ?? (
                    <span className="muted">—</span>
                  )}
                </span>
                <span
                  className={`status-label ${rerunning ? 'processing' : m.status}`}
                >
                  <i />
                  {rerunning
                    ? 'Đang xử lý lại'
                    : {
                        ready: 'Đã hoàn thành',
                        processing: 'Đang xử lý',
                        failed: 'Xử lý lỗi',
                        queued: 'Chờ xử lý',
                        partial: 'Hoàn thành một phần',
                      }[m.status]}
                </span>
                <ArrowUpRightIcon className="row-arrow" />
              </>
            )
            return (
              <Fragment key={m.id}>
                {compact && search && index === 0 ? (
                  <h2 className="day-heading">
                    {meetingsQuery.data?.total} kết quả
                  </h2>
                ) : (
                  !search &&
                  startsDay && (
                    <h2 className="day-heading">
                      <time dateTime={day}>{dayLabel(day)}</time>
                    </h2>
                  )
                )}
                {meetingsQuery.isPlaceholderData ? (
                  <div className="meeting-row" aria-disabled="true">
                    {content}
                  </div>
                ) : (
                  <Link className="meeting-row" to={`/meetings/${m.id}`}>
                    {content}
                  </Link>
                )}
              </Fragment>
            )
          })}
          {meetingsQuery.isSuccess && !meetings.length && (
            <div className="empty-state">
              <MagnifyingGlassIcon size={28} />
              <h2>
                {search
                  ? 'Không tìm thấy cuộc họp'
                  : filter !== 'all'
                    ? 'Không có cuộc họp ở trạng thái này'
                    : 'Chưa có cuộc họp'}
              </h2>
              <p>
                {search
                  ? 'Thử từ khóa khác hoặc chọn “Tất cả”.'
                  : filter !== 'all'
                    ? 'Chọn “Tất cả” hoặc thử trạng thái khác.'
                    : scope === 'shared'
                      ? 'Cuộc họp sẽ hiện ở đây khi có người chia sẻ cho bạn.'
                      : 'Tạo cuộc họp mới để bắt đầu.'}
              </p>
              <button
                className="button secondary"
                onClick={() => {
                  setQuery('')
                  setSearch('')
                  setFilter('all')
                  setPage(1)
                }}
              >
                Xóa bộ lọc
              </button>
            </div>
          )}
        </div>
        {meetingsQuery.isSuccess && (
          <p className="list-footer">
            Hiển thị {meetings.length} trên {meetingsQuery.data.total} cuộc họp
          </p>
        )}
        {(meetingsQuery.data?.total ?? 0) >
          (meetingsQuery.data?.page_size ?? 10) && (
          <nav aria-label="Phân trang cuộc họp">
            <button disabled={page <= 1} onClick={() => setPage(page - 1)}>
              Trang trước
            </button>
            <span>Trang {page}</span>
            <button
              disabled={
                page * (meetingsQuery.data?.page_size ?? 10) >=
                (meetingsQuery.data?.total ?? 0)
              }
              onClick={() => setPage(page + 1)}
            >
              Trang sau
            </button>
          </nav>
        )}
      </main>
    </>
  )
}
