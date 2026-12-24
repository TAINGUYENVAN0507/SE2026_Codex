export function UnreadBadge({ count }: { count: number }) {
  if (count <= 0) return null
  return (
    <span className="chat-unread">
      <span aria-hidden="true">{count > 99 ? '99+' : count}</span>
      <span className="sr-only">{count} tin chưa đọc</span>
    </span>
  )
}
