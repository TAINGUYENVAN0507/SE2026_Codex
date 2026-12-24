import { useQuery } from '@tanstack/react-query'
import { getSummary, listActionItems } from '../../api/client'
import type { Meeting } from './model'
import { formatDate } from './model'
import { EvidenceLinks } from './EvidenceLinks'
import { groupError } from '../groups/feedback'
import { LoadingSkeleton } from '../../components/LoadingSkeleton'
type Props = { meeting: Meeting; onSeek: (seconds: number) => void }
export function ReadOnlySummary({ meeting, onSeek }: Props) {
  const query = useQuery({
    queryKey: ['summary', meeting.id],
    queryFn: () => getSummary(meeting.id),
    retry: false,
    refetchInterval: 5000,
  })
  if (query.isPending)
    return <LoadingSkeleton kind="summary" label="Đang tải tóm tắt…" />
  if (query.isError)
    return (
      <div role="alert">
        <p>{groupError(query.error)}</p>
        <button onClick={() => void query.refetch()}>Thử lại</button>
      </div>
    )
  const content = query.data.content
  if (query.data.status !== 'ready' || !content)
    return (
      <p role="status">
        {query.data.status === 'pending'
          ? 'Đang tạo tóm tắt…'
          : 'Chưa có bản tóm tắt để xem.'}
      </p>
    )
  return (
    <>
      <section className="note-section">
        <h2>Tổng quan</h2>
        <p>{content.overview}</p>
      </section>
      {(['key_points', 'decisions'] as const).map((key) => (
        <section key={key} className="note-section">
          <h2>{key === 'key_points' ? 'Ý chính' : 'Quyết định'}</h2>
          {(content[key] ?? []).map((point, index) => (
            <p key={index}>
              {point.text}{' '}
              <EvidenceLinks
                ids={point.evidence_segment_ids}
                segments={meeting.segments}
                onSeek={onSeek}
              />
            </p>
          ))}
        </section>
      ))}
    </>
  )
}
export function ReadOnlyTasks({ meeting, onSeek }: Props) {
  const query = useQuery({
    queryKey: ['action-items', meeting.id],
    queryFn: () => listActionItems(meeting.id),
    retry: false,
    refetchInterval: 5000,
  })
  if (query.isPending)
    return <LoadingSkeleton kind="summary" label="Đang tải công việc…" />
  if (query.isError)
    return (
      <div role="alert">
        <p>{groupError(query.error)}</p>
        <button onClick={() => void query.refetch()}>Thử lại</button>
      </div>
    )
  const items = query.data.items ?? []
  if (!items.length)
    return <p className="empty-state compact">Chưa có công việc.</p>
  return (
    <div className="tasks">
      {items.map((item) => (
        <article className="task" key={item.id}>
          <div className="task-body">
            <strong>{item.description}</strong>
            <p className="task-meta">
              {item.status === 'done' ? 'Đã hoàn thành' : 'Cần làm'} ·{' '}
              {item.assignee_name || 'Chưa phân công'} ·{' '}
              {item.due_date ? formatDate(item.due_date) : 'Chưa có hạn'}
            </p>
            <EvidenceLinks
              ids={item.evidence_segment_ids}
              segments={meeting.segments}
              onSeek={onSeek}
            />
          </div>
        </article>
      ))}
    </div>
  )
}
