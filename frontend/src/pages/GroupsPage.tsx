import { usePhone } from '../components/usePhone'
import { SymbolIcon } from '../components/PhoneUI'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { createGroup } from '../api/client'
import { Topbar } from '../components/Topbar'
import { LoadingSkeleton } from '../components/LoadingSkeleton'
import { groupError } from '../features/groups/feedback'
import { useGroupsQuery } from '../features/groups/useGroupsQuery'

export function GroupsPage() {
  const phone = usePhone()
  const [createOpen, setCreateOpen] = useState(false)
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
      setCreateOpen(false)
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
          {phone && (
            <button
              className="round-action"
              aria-label="Tạo nhóm mới"
              aria-expanded={createOpen}
              onClick={() => setCreateOpen(!createOpen)}
            >
              <SymbolIcon name={createOpen ? 'close' : 'add'} />
            </button>
          )}
        </div>
        <form
          hidden={phone && !createOpen}
          onSubmit={(e) => void create(e)}
          className="group-create"
        >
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
          <h2>{phone ? 'Nhóm của tôi' : 'Nhóm của bạn'}</h2>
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
              {query.data.items.map((g, index) => (
                <li key={g.id}>
                  <Link to={'/groups/' + g.id} className="resource-row">
                    {phone && (
                      <span className="group-symbol">
                        <SymbolIcon
                          name={
                            (['layers', 'draw', 'campaign'] as const)[index % 3]
                          }
                          size={24}
                        />
                      </span>
                    )}
                    <span>
                      <strong>{g.name}</strong>
                      <small>
                        {g.member_count} thành viên ·{' '}
                        {g.is_owner ? 'Bạn là chủ nhóm' : 'Thành viên'}
                      </small>
                    </span>
                    {phone ? (
                      <SymbolIcon name="next" size={21} />
                    ) : (
                      <span aria-hidden="true">→</span>
                    )}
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
