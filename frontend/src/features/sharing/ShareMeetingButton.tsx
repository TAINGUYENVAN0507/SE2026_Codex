import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { listGroups, shareMeeting } from '../../api/client'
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
  const groups = useQuery({ queryKey: ['groups'], queryFn: listGroups })
  const [kind, setKind] = useState<'group' | 'user'>('group'),
    [groupId, setGroupId] = useState(''),
    [email, setEmail] = useState(''),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [notice, setNotice] = useState('')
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

      <div className="dialog-actions">
        <button className="button secondary" disabled={busy} onClick={onClose}>
          Đóng
        </button>
      </div>
    </>
  )
}
