import { useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  addGroupMember,
  deleteGroup,
  getGroup,
  removeGroupMember,
} from '../api/client'
import { useMe } from '../features/auth/useMe'
import { groupError } from '../features/groups/feedback'
import { Dialog } from '../components/Dialog'
import { Topbar } from '../components/Topbar'
import { LoadingSkeleton } from '../components/LoadingSkeleton'

export function GroupDetailPage() {
  const { groupId = '' } = useParams(),
    navigate = useNavigate(),
    client = useQueryClient(),
    me = useMe()
  const query = useQuery({
    queryKey: ['group', groupId],
    queryFn: () => getGroup(groupId),
  })
  const [adding, setAdding] = useState(false),
    [email, setEmail] = useState(''),
    [error, setError] = useState(''),
    [busy, setBusy] = useState(false)
  const [confirm, setConfirm] = useState<{
    kind: 'delete' | 'remove' | 'leave'
    userId?: string
    name?: string
  } | null>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  async function change(operation: () => Promise<unknown>, done: () => void) {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      await operation()
      done()
      await client.invalidateQueries({ queryKey: ['groups'] })
      await client.invalidateQueries({ queryKey: ['group', groupId] })
      await client.invalidateQueries({ queryKey: ['meetings'] })
    } catch (cause) {
      setError(groupError(cause))
    } finally {
      setBusy(false)
    }
  }
  const g = query.data
  const close = () => {
    if (!busy) {
      setAdding(false)
      setConfirm(null)
      setError('')
    }
  }
  return (
    <>
      <Topbar />
      <main className="collaboration-page">
        <Link className="back-link" to="/groups">
          ← Tất cả nhóm
        </Link>
        {query.isPending ? (
          <LoadingSkeleton kind="list" label="Đang tải thành viên…" />
        ) : query.isError ? (
          <div role="alert">
            <h1>Không mở được nhóm</h1>
            <p>{groupError(query.error)}</p>
            <button
              className="button secondary"
              onClick={() => void query.refetch()}
            >
              Thử lại
            </button>
          </div>
        ) : (
          g && (
            <>
              <div className="page-heading">
                <h1>{g.name}</h1>
              </div>
              {!adding && !confirm && error && (
                <p role="alert" className="form-error">
                  {error}
                </p>
              )}
              <section className="group-directory" aria-label="Thành viên nhóm">
                <div className="section-heading">
                  <h2>Thành viên</h2>
                  {g.is_owner && (
                    <button
                      ref={trigger}
                      className="button primary"
                      onClick={() => {
                        setAdding(true)
                        setError('')
                      }}
                    >
                      Thêm thành viên
                    </button>
                  )}
                </div>
                <ul className="resource-list">
                  {g.members.map((m) => (
                    <li key={m.user_id} className="resource-row">
                      <span className="member-description">
                        <strong>
                          {m.display_name}
                          {m.user_id === me.data?.user.id ? ' (bạn)' : ''}
                        </strong>
                        <small>
                          {m.email}
                          {m.is_owner ? ' · Chủ nhóm' : ''}
                        </small>
                      </span>
                      {g.is_owner && m.user_id !== me.data?.user.id && (
                        <button
                          className="button quiet small"
                          aria-label={'Xóa khỏi nhóm ' + m.display_name}
                          onClick={() => {
                            setError('')
                            setConfirm({
                              kind: 'remove',
                              userId: m.user_id,
                              name: m.display_name,
                            })
                          }}
                        >
                          Xóa khỏi nhóm
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              </section>
              {adding && (
                <Dialog
                  title="Thêm thành viên"
                  returnFocusRef={trigger}
                  onClose={close}
                >
                  <p className="dialog-description">
                    Người mới xem được các cuộc họp đã chia sẻ cho nhóm. Chỉ
                    thêm khi đã có sự đồng ý phù hợp.
                  </p>
                  <form
                    onSubmit={(e) => {
                      e.preventDefault()
                      void change(
                        () => addGroupMember(groupId, email.trim()),
                        () => {
                          setAdding(false)
                          setEmail('')
                        },
                      )
                    }}
                  >
                    <label className="field-label" htmlFor="member-email">
                      Email đã đăng ký
                    </label>
                    <input
                      id="member-email"
                      type="email"
                      autoComplete="off"
                      required
                      maxLength={254}
                      value={email}
                      disabled={busy}
                      onChange={(e) => setEmail(e.target.value)}
                    />
                    {error && (
                      <p role="alert" className="form-error">
                        {error}
                      </p>
                    )}
                    <div className="dialog-actions">
                      <button type="button" disabled={busy} onClick={close}>
                        Hủy
                      </button>
                      <button className="button primary" disabled={busy}>
                        {busy ? 'Đang thêm…' : 'Thêm vào nhóm'}
                      </button>
                    </div>
                  </form>
                </Dialog>
              )}
              {confirm && (
                <Dialog
                  title={
                    confirm.kind === 'delete'
                      ? 'Xóa nhóm?'
                      : confirm.kind === 'leave'
                        ? 'Rời nhóm?'
                        : 'Xóa thành viên?'
                  }
                  onClose={close}
                >
                  <p className="dialog-description">
                    {confirm.kind === 'remove'
                      ? `${confirm.name} sẽ mất quyền xem những cuộc họp chỉ chia sẻ qua nhóm này.`
                      : confirm.kind === 'delete'
                        ? 'Bạn không thể khôi phục nhóm sau khi xóa.'
                        : g.is_owner
                          ? 'Quyền chủ sẽ chuyển cho thành viên vào sớm nhất; nếu không còn ai thì nhóm bị xóa.'
                          : 'Bạn sẽ mất quyền xem nội dung được chia sẻ qua nhóm.'}
                  </p>
                  {error && (
                    <p role="alert" className="form-error">
                      {error}
                    </p>
                  )}
                  <div className="dialog-actions">
                    <button disabled={busy} onClick={close}>
                      Giữ lại
                    </button>
                    <button
                      className="button danger"
                      disabled={busy}
                      onClick={() =>
                        void change(
                          () =>
                            confirm.kind === 'delete'
                              ? deleteGroup(groupId)
                              : removeGroupMember(
                                  groupId,
                                  confirm.kind === 'leave'
                                    ? me.data!.user.id
                                    : confirm.userId!,
                                ),
                          () => {
                            setConfirm(null)
                            if (confirm.kind !== 'remove')
                              navigate('/groups', { replace: true })
                          },
                        )
                      }
                    >
                      {busy ? 'Đang xử lý…' : 'Xác nhận'}
                    </button>
                  </div>
                </Dialog>
              )}
            </>
          )
        )}
      </main>
    </>
  )
}
