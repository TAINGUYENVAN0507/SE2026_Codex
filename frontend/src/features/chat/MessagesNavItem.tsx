import { NavLink } from 'react-router-dom'
import { useConversationsQuery } from './useConversationsQuery'
import { UnreadBadge } from './UnreadBadge'
export function MessagesNavItem() {
  const query = useConversationsQuery(),
    count =
      query.data?.items.reduce(
        (total, c) => total + Math.max(0, c.unread_count),
        0,
      ) || 0
  return (
    <NavLink to="/messages" className="nav-item">
      Tin nhắn
      <UnreadBadge count={count} />
    </NavLink>
  )
}
