import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  listGroups,
  listShares,
  revokeShare,
  shareMeeting,
} from '../../api/client'
import { Dialog } from '../../components/Dialog'
import { groupError } from '../groups/feedback'

export function ShareMeetingButton({ meetingId }: { meetingId: string }) {
  const trigger = useRef<HTMLButtonElement>(null)
  const [open, setOpen] = useState(false)
  return (
    <>
      <button
        ref={trigger}
        className="button secondary"
        onClick={() => setOpen(true)}
      >
        Chia sẻ
      </button>
      {open && (
        <Dialog
          title="Chia sẻ cuộc họp"
          returnFocusRef={trigger}
          onClose={() => setOpen(false)}
        >
          <ShareContent meetingId={meetingId} onClose={() => setOpen(false)} />
        </Dialog>
      )}
    </>
  )
}
function ShareContent({
  meetingId,
  onClose,
}: {
  meetingId: string
  onClose: () => void
}) {
  const client = useQueryClient()
  const firstControl = useRef<HTMLButtonElement>(null),
    restoreFocus = useRef(false)
  const groups = useQuery({ queryKey: ['groups'], queryFn: listGroups })
  const shares = useQuery({
    queryKey: ['shares', meetingId],
    queryFn: () => listShares(meetingId),
  })
  const [kind, setKind] = useState<'group' | 'user'>('group'),
    [groupId, setGroupId] = useState(''),
    [email, setEmail] = useState(''),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [notice, setNotice] = useState('')
  useEffect(() => {
    if (!busy && restoreFocus.current) {
      restoreFocus.current = false
      firstControl.current?.focus()
    }
  }, [busy])
  async function send(event: React.FormEvent) {
    event.preventDefault()
    if (busy) return
    if (kind === 'group' && !groupId) {
      setError('Hãy chọn một nhóm.')
      return
    }
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await shareMeeting(
        meetingId,
        kind === 'group' ? { group_id: groupId } : { email: email.trim() },
      )
      await client.invalidateQueries({ queryKey: ['shares', meetingId] })
      setNotice('Đã chia sẻ cuộc họp.')
      if (kind === 'user') setEmail('')
    } catch (cause) {
      setError(groupError(cause))
    } finally {
      setBusy(false)
    }
  }
  async function revoke(id: string) {
    if (busy) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await revokeShare(meetingId, id)
      await client.invalidateQueries({ queryKey: ['shares', meetingId] })
      await client.invalidateQueries({ queryKey: ['meetings'] })
      restoreFocus.current = true
      setNotice('Đã thu hồi quyền xem.')
    } catch (cause) {
      setError(groupError(cause))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <p className="dialog-description">
        Người nhận xem được biên bản và nghe được bản ghi. Chỉ chia sẻ khi người
        tham gia đã đồng ý.
      </p>
      <form className="share-form" onSubmit={(e) => void send(e)}>
        <fieldset disabled={busy}>
          <legend>Chia sẻ cho</legend>
          <div className="scope-tabs" role="group" aria-label="Loại người nhận">
            <button
              type="button"
              ref={firstControl}
              aria-pressed={kind === 'group'}
              onClick={() => {
                setKind('group')
                setError('')
              }}
            >
              Nhóm
            </button>
            <button
              type="button"
              aria-pressed={kind === 'user'}
              onClick={() => {
                setKind('user')
                setError('')
              }}
            >
              Một người
            </button>
          </div>
          {kind === 'user' ? (
            <>
              <label className="field-label" htmlFor="share-email">
                Email đã đăng ký
              </label>
              <input
                id="share-email"
                type="email"
                required
                maxLength={254}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </>
          ) : groups.isPending ? (
            <p role="status">Đang tải nhóm…</p>
          ) : groups.isError ? (
            <div role="alert">
              <p>{groupError(groups.error)}</p>
              <button type="button" onClick={() => void groups.refetch()}>
                Tải lại nhóm
              </button>
            </div>
          ) : groups.data.items.length ? (
            <>
              <label className="field-label" htmlFor="share-group">
                Chọn nhóm
              </label>
              <select
                id="share-group"
                required
                value={groupId}
                onChange={(e) => setGroupId(e.target.value)}
              >
                <option value="">Chọn một nhóm</option>
                {groups.data.items.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name}
                  </option>
                ))}
              </select>
              <p className="dialog-description">
                Thành viên được thêm vào nhóm sau này cũng xem được cuộc họp
                này.
              </p>
            </>
          ) : (
            <p>
              Chưa có nhóm nào.{' '}
              <Link className="text-link" to="/groups">
                Tạo nhóm
              </Link>{' '}
              hoặc chọn “Một người”.
            </p>
          )}
          <button
            className="button primary"
            disabled={busy || (kind === 'group' && !groupId)}
          >
            {busy ? 'Đang xử lý…' : 'Chia sẻ cuộc họp'}
          </button>
        </fieldset>
      </form>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      {notice && <p role="status">{notice}</p>}
      <section className="share-recipients" aria-label="Đang có quyền xem">
        <h3>Đang có quyền xem</h3>
        {shares.isPending ? (
          <p role="status">Đang tải lượt chia sẻ…</p>
        ) : shares.isError ? (
          <div role="alert">
            <p>{groupError(shares.error)}</p>
            <button
              className="button secondary"
              onClick={() => void shares.refetch()}
            >
              Tải lại lượt chia sẻ
            </button>
          </div>
        ) : !shares.data.items.length ? (
          <p className="dialog-description">
            Chưa chia sẻ cho ai. Hiện chỉ bạn xem được cuộc họp.
          </p>
        ) : (
          <ul className="resource-list">
            {shares.data.items.map((s) => (
              <li className="resource-row" key={s.id}>
                <span>
                  <strong>
                    {s.kind === 'group' ? s.group?.name : s.user?.display_name}
                  </strong>
                  <small>
                    {s.kind === 'group' ? 'Nhóm' : s.user?.email} · Chỉ xem
                  </small>
                </span>
                <button
                  className="button quiet small"
                  aria-label={
                    'Thu hồi ' + (s.group?.name ?? s.user?.display_name)
                  }
                  disabled={busy}
                  onClick={() => void revoke(s.id)}
                >
                  Thu hồi
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
      <div className="dialog-actions">
        <Link
          to="/messages"
          state={{ meetingId }}
          className="button secondary"
          aria-disabled={busy}
          onClick={(event) => {
            if (busy) event.preventDefault()
          }}
        >
          Gửi vào tin nhắn
        </Link>
        <button className="button secondary" disabled={busy} onClick={onClose}>
          Đóng
        </button>
      </div>
    </>
  )
}
