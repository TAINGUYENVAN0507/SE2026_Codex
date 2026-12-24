import { useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { listMeetings, getMeeting } from '../../api/client'
import { Dialog } from '../../components/Dialog'
import { groupError } from '../groups/feedback'
import { formatDate } from '../meetings/model'
import { MEETING_SEARCH_MAX_LENGTH } from '../meetings/limits'
export function SendMeetingButton({
  send,
  busy,
  retrySeconds,
  disabled,
  presetMeetingId,
}: {
  send: (id: string) => Promise<boolean>
  busy: boolean
  retrySeconds: number
  disabled: boolean
  presetMeetingId?: string
}) {
  const trigger = useRef<HTMLButtonElement>(null),
    navigate = useNavigate(),
    location = useLocation()
  const [open, setOpen] = useState(Boolean(presetMeetingId)),
    [selected, setSelected] = useState(presetMeetingId || ''),
    [page, setPage] = useState(1),
    [search, setSearch] = useState(''),
    [error, setError] = useState('')
  const query = useQuery({
    queryKey: ['chat-owned-meetings', page, search],
    queryFn: () => listMeetings(page, undefined, search, 'owned'),
    enabled: open,
    retry: false,
  })
  const preset = useQuery({
    queryKey: ['chat-selected-meeting', presetMeetingId],
    queryFn: () => getMeeting(presetMeetingId!),
    enabled: open && Boolean(presetMeetingId),
    retry: false,
  })
  const items = query.data?.items || [],
    extra =
      preset.data &&
      preset.data.access !== 'viewer' &&
      !items.some((m) => m.id === preset.data.id)
        ? [preset.data]
        : []
  const available = [...extra, ...items].filter((m) => m.access !== 'viewer'),
    chosen = available.find((m) => m.id === selected)
  async function submit(event: React.FormEvent) {
    event.preventDefault()
    if (!chosen || busy || retrySeconds || disabled) return
    setError('')
    if (await send(chosen.id)) {
      setOpen(false)
      if (presetMeetingId)
        navigate(location.pathname, { replace: true, state: null })
    } else
      setError('Chưa gửi được cuộc họp. Hãy thử lại; mã tin cũ vẫn được giữ.')
  }
  return (
    <>
      <button
        ref={trigger}
        type="button"
        className="button secondary"
        aria-label="Đính kèm cuộc họp"
        disabled={disabled || busy || retrySeconds > 0}
        onClick={() => {
          setError('')
          setOpen(true)
        }}
      >
        Cuộc họp
      </button>
      {open && (
        <Dialog
          title="Gửi cuộc họp"
          returnFocusRef={trigger}
          onClose={() => {
            if (!busy) setOpen(false)
          }}
        >
          <form
            className="chat-meeting-picker"
            onSubmit={(e) => void submit(e)}
          >
            <p className="dialog-description">
              Người nhận sẽ xem được biên bản và nghe được bản ghi. Chỉ gửi khi
              người tham gia đã đồng ý.
            </p>
            <label className="field-label" htmlFor="chat-meeting-search">
              Tìm cuộc họp của bạn
            </label>
            <input
              id="chat-meeting-search"
              type="search"
              value={search}
              maxLength={MEETING_SEARCH_MAX_LENGTH}
              disabled={busy}
              onChange={(e) => {
                setSearch(e.target.value)
                setPage(1)
              }}
            />
            {query.isPending ? (
              <p role="status">Đang tải cuộc họp…</p>
            ) : query.isError ? (
              <div role="alert">
                <p>{groupError(query.error)}</p>
                <button type="button" onClick={() => void query.refetch()}>
                  Tải lại cuộc họp
                </button>
              </div>
            ) : (
              <fieldset disabled={busy}>
                <legend>Chọn cuộc họp để gửi</legend>
                {!available.length ? (
                  <p>Chưa có cuộc họp phù hợp.</p>
                ) : (
                  available.map((m) => (
                    <label key={m.id} className="chat-meeting-option">
                      <input
                        type="radio"
                        name="meeting"
                        value={m.id}
                        checked={selected === m.id}
                        onChange={() => setSelected(m.id)}
                      />
                      <span>
                        <strong>{m.title}</strong>
                        <small>
                          {m.meeting_date
                            ? formatDate(m.meeting_date)
                            : 'Chưa có ngày'}
                        </small>
                      </span>
                    </label>
                  ))
                )}
              </fieldset>
            )}
            {preset.isError && (
              <p className="form-error" role="alert">
                {groupError(preset.error)}
              </p>
            )}
            {preset.data?.access === 'viewer' && (
              <p role="alert">Chỉ gửi được cuộc họp của bạn.</p>
            )}
            {(query.data?.total || 0) > (query.data?.page_size || 10) && (
              <nav
                className="chat-picker-pages"
                aria-label="Trang cuộc họp để gửi"
              >
                <button
                  type="button"
                  disabled={busy || page <= 1}
                  onClick={() => setPage((p) => p - 1)}
                >
                  Trang trước
                </button>
                <span>Trang {page}</span>
                <button
                  type="button"
                  disabled={
                    busy ||
                    page * (query.data?.page_size || 10) >=
                      (query.data?.total || 0)
                  }
                  onClick={() => setPage((p) => p + 1)}
                >
                  Trang sau
                </button>
              </nav>
            )}
            {error && (
              <p className="form-error" role="alert">
                {error}
              </p>
            )}
            {retrySeconds > 0 && (
              <p role="status">Chờ {retrySeconds} giây để gửi lại.</p>
            )}
            <div className="dialog-actions">
              <button
                type="button"
                className="button secondary"
                disabled={busy}
                onClick={() => setOpen(false)}
              >
                Hủy
              </button>
              <button
                className="button primary"
                disabled={!chosen || busy || retrySeconds > 0 || disabled}
              >
                {busy ? 'Đang gửi…' : 'Gửi cuộc họp'}
              </button>
            </div>
          </form>
        </Dialog>
      )}
    </>
  )
}
