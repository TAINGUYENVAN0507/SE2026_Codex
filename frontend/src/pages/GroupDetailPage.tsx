import { usePhone } from '../components/usePhone'
import { PhoneHeader } from '../components/PhoneUI'
import { OpenGroupConversation } from '../features/chat/OpenGroupConversation'
import { useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  addGroupMember,
  deleteGroup,
  getGroup,
  removeGroupMember,
  renameGroup,
} from '../api/client'
import { useMe } from '../features/auth/useMe'
import { groupError } from '../features/groups/feedback'
import { Dialog } from '../components/Dialog'
import { Topbar } from '../components/Topbar'
import { LoadingSkeleton } from '../components/LoadingSkeleton'

export function GroupDetailPage() {
  const phone = usePhone()
  const { groupId = '' } = useParams(),
    navigate = useNavigate(),
    client = useQueryClient(),
    me = useMe()
  const query = useQuery({
    queryKey: ['group', groupId],
    queryFn: () => getGroup(groupId),
  })
  const [adding, setAdding] = useState(false),
    [renaming, setRenaming] = useState(false),
    [name, setName] = useState(''),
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
        {phone ? (
          <PhoneHeader title="Nhóm" to="/groups" back="Tất cả nhóm" />
        ) : (
          <Link className="back-link" to="/groups">
            ← Tất cả nhóm
          </Link>
        )}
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
                <div>
                  {renaming ? (
                    <form
                      className="inline-controls"
                      onSubmit={(e) => {
                        e.preventDefault()
                        if (!name.trim()) {
                          setError('Tên nhóm không được để trống.')
                          return
                        }
                        void change(
                          () => renameGroup(groupId, name.trim()),
                          () => setRenaming(false),
                        )
                      }}
                    >
                      <label className="sr-only" htmlFor="rename-group">
                        Tên nhóm
                      </label>
                      <input
                        id="rename-group"
                        value={name}
                        maxLength={100}
                        required
                        disabled={busy}
                        onChange={(e) => setName(e.target.value)}
                      />
                      <button className="button primary" disabled={busy}>
                        Lưu tên
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => {
                          setRenaming(false)
                          setError('')
                        }}
                      >
                        Hủy
                      </button>
                    </form>
                  ) : (
                    <h1>{g.name}</h1>
                  )}
                  <p className="page-description">
                    {g.member_count} thành viên ·{' '}
                    {g.is_owner ? 'Bạn là chủ nhóm' : 'Bạn là thành viên'}
                  </p>
                </div>
                {g.is_owner && !renaming && (
                  <button
                    className="button secondary"
                    onClick={() => {
                      setName(g.name)
                      setRenaming(true)
                      setError('')
                    }}
                  >
                    Đổi tên nhóm
                  </button>
                )}
              </div>
              {!adding && !confirm && error && (
                <p role="alert" className="form-error">
                  {error}
                </p>
              )}
              <OpenGroupConversation key={groupId} groupId={groupId} />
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
              <section
                className="group-exit"
                aria-label="Quản lý tư cách thành viên"
              >
                <div>
                  <h2>Rời nhóm</h2>
                  <p>
                    {g.is_owner
                      ? 'Quyền chủ nhóm sẽ chuyển cho người vào sớm nhất. Nhóm rỗng sẽ bị xóa.'
                      : 'Bạn sẽ mất quyền xem những cuộc họp chỉ được chia sẻ qua nhóm này.'}
                  </p>
                </div>
                <button
                  className="button secondary"
                  onClick={() => {
                    setError('')
                    setConfirm({ kind: 'leave' })
                  }}
                >
                  Rời nhóm
                </button>
              </section>
              {g.is_owner && (
                <section className="group-exit">
                  <div>
                    <h2>Xóa nhóm</h2>
                    <p>
                      Xóa nhóm và các lượt chia sẻ cho nhóm. Cuộc họp gốc vẫn
                      được giữ.
                    </p>
                  </div>
                  <button
                    className="button danger"
                    onClick={() => {
                      setError('')
                      setConfirm({ kind: 'delete' })
                    }}
                  >
                    Xóa nhóm
                  </button>
                </section>
              )}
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
