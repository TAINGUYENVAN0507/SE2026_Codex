import { NavLink } from 'react-router-dom'
import { SymbolIcon } from '../../components/PhoneUI'
import { usePhone } from '../../components/usePhone'
import { usePhonePreference } from '../../components/phonePreferences'
import { useConversationsQuery } from './useConversationsQuery'
import { UnreadBadge } from './UnreadBadge'
export function MessagesNavItem() {
  const phone = usePhone()
  const [alerts] = usePhonePreference('alerts')
  const query = useConversationsQuery(),
    count =
      query.data?.items.reduce(
        (total, c) => total + Math.max(0, c.unread_count),
        0,
      ) || 0
  return (
    <NavLink to="/messages" className="nav-item">
      {phone && <SymbolIcon name="chat" size={26} />}
      Tin nhắn
      {(!phone || alerts) && <UnreadBadge count={count} />}
    </NavLink>
  )
}
