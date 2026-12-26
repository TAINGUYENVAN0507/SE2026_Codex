import { usePhone } from '../../components/usePhone'
import { initials } from '../meetings/model'
import { UnreadBadge } from './UnreadBadge'
import { NavLink } from 'react-router-dom'
import type { ConversationData } from '../../api/client'
import { meetingClock } from '../meetings/dateTime'
function conversationPreview(c: ConversationData) {
  return !c.last_message
    ? 'Chưa có tin nhắn'
    : c.last_message.kind === 'meeting'
      ? 'Đã gửi một cuộc họp'
      : c.last_message.body
}
export function ConversationList({
  items,
  meetingId,
}: {
  items: ConversationData[]
  meetingId?: string
}) {
  const phone = usePhone()
  return (
    <nav className="conversation-list" aria-label="Danh sách hội thoại">
      {items.map((c) => (
        <NavLink
          key={c.id}
          to={'/messages/' + c.id}
          state={meetingId ? { meetingId } : undefined}
          className={({ isActive }) =>
            'conversation-row' + (isActive ? ' selected' : '')
          }
        >
          <span className="conversation-avatar" aria-hidden="true">
            {phone
              ? initials(c.title)
              : c.title.trim().slice(0, 1).toLocaleUpperCase('vi')}
          </span>
          <span className="conversation-copy">
            <strong>{c.title}</strong>
            <span>{conversationPreview(c)}</span>
          </span>
          <span className="conversation-side">
            {c.last_message_at && (
              <time dateTime={c.last_message_at}>
                {meetingClock(c.last_message_at)}
              </time>
            )}
            <UnreadBadge count={c.unread_count} />
          </span>
        </NavLink>
      ))}
    </nav>
  )
}
