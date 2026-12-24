import { Link } from 'react-router-dom'
import { FileTextIcon } from '@phosphor-icons/react/dist/csr/FileText'
import type { ChatMessage } from '../../api/client'
import { formatDate } from '../meetings/model'
const states = {
  queued: 'Chờ xử lý',
  processing: 'Đang xử lý',
  ready: 'Đã hoàn thành',
  partial: 'Hoàn thành một phần',
  failed: 'Xử lý lỗi',
}
export function MeetingCard({
  card,
}: {
  card: NonNullable<ChatMessage['meeting']>
}) {
  if (!card.available || !card.id)
    return (
      <div className="chat-card-unavailable" role="note">
        Không còn được chia sẻ
      </div>
    )
  return (
    <Link className="chat-meeting-card" to={'/meetings/' + card.id}>
      <FileTextIcon size={24} aria-hidden="true" />
      <span>
        <strong>{card.title || 'Cuộc họp'}</strong>
        <small>
          {card.meeting_date ? formatDate(card.meeting_date) : 'Chưa có ngày'} ·{' '}
          {card.status ? states[card.status] : 'Chưa có trạng thái'}
        </small>
        <span className="chat-card-action">Mở biên bản</span>
      </span>
    </Link>
  )
}
