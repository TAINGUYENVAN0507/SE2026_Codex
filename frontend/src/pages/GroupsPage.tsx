import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { createGroup } from '../api/client'
import { Topbar } from '../components/Topbar'
import { LoadingSkeleton } from '../components/LoadingSkeleton'
import { groupError } from '../features/groups/feedback'
import { useGroupsQuery } from '../features/groups/useGroupsQuery'

export function GroupsPage() {
  const client = useQueryClient()
  const query = useGroupsQuery()
  const [name, setName] = useState(''),
    [busy, setBusy] = useState(false),
    [error, setError] = useState('')
  async function create(event: React.FormEvent) {
    event.preventDefault()
    if (busy) return
    if (!name.trim() || name.trim().length > 100) {
      setError('Tên nhóm cần từ 1 đến 100 ký tự.')
      return
    }
    setBusy(true)
    setError('')
    try {
      await createGroup(name.trim())
      setName('')
      await client.invalidateQueries({ queryKey: ['groups'] })
    } catch (cause) {
      setError(groupError(cause))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <Topbar />
      <main className="collaboration-page">
        <div className="page-heading">
          <div>
            <h1>Nhóm</h1>
            <p className="page-description">
              Cùng xem biên bản trong một không gian chung.
            </p>
          </div>
        </div>
        <form onSubmit={(e) => void create(e)} className="group-create">
          <label htmlFor="group-name">Tên nhóm mới</label>
          <div className="inline-controls">
            <input
              id="group-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={100}
              required
              disabled={busy}
              placeholder="Ví dụ: Nhóm sản phẩm"
            />
            <button className="button primary" disabled={busy}>
              {busy ? 'Đang tạo…' : 'Tạo nhóm'}
            </button>
          </div>
          {error && (
            <p role="alert" className="form-error">
              {error}
            </p>
          )}
        </form>
        <section aria-label="Các nhóm của bạn" className="group-directory">
          <h2>Nhóm của bạn</h2>
          {query.isPending ? (
            <LoadingSkeleton kind="list" label="Đang tải nhóm…" />
          ) : query.isError ? (
            <div role="alert">
              <p>{groupError(query.error)}</p>
              <button
                className="button secondary"
                onClick={() => void query.refetch()}
              >
                Thử lại
              </button>
            </div>
          ) : !query.data.items.length ? (
            <div className="empty-state">
              <h3>Chưa có nhóm nào</h3>
              <p>
                Tạo nhóm ở phía trên để chia sẻ cuộc họp với các thành viên.
              </p>
            </div>
          ) : (
            <ul className="resource-list">
              {query.data.items.map((g) => (
                <li key={g.id}>
                  <Link to={'/groups/' + g.id} className="resource-row">
                    <span>
                      <strong>{g.name}</strong>
                      <small>
                        {g.member_count} thành viên ·{' '}
                        {g.is_owner ? 'Bạn là chủ nhóm' : 'Thành viên'}
                      </small>
                    </span>
                    <span aria-hidden="true">→</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </main>
    </>
  )
}
