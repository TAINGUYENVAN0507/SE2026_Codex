import { useLayoutEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import type { ConversationData } from '../../api/client'
import { useMe } from '../auth/useMe'
import { groupError } from '../groups/feedback'
import { useChatAccessLoss } from './useChatAccessLoss'
import { useMessagesQuery } from './useMessagesQuery'
import { MessageBubble } from './MessageBubble'
export function ChatThread({
  id,
  conversation,
}: {
  id: string
  conversation?: ConversationData
}) {
  const lost = useChatAccessLoss(id),
    query = useMessagesQuery(id, !lost),
    me = useMe()
  const scroller = useRef<HTMLDivElement>(null),
    following = useRef(true)
  const [atBottom, setAtBottom] = useState(true),
    [seen, setSeen] = useState(0)
  const items = query.data?.items,
    last = items?.at(-1)?.seq || 0
  useLayoutEffect(() => {
    const element = scroller.current
    if (element && following.current) element.scrollTop = element.scrollHeight
  }, [items])
  if (lost)
    return (
      <section className="chat-empty" aria-label="Khung hội thoại">
        <h2>Không tìm thấy hội thoại</h2>
        <p>Hội thoại không còn tồn tại hoặc bạn không còn quyền tham gia.</p>
        <Link className="text-link" to="/messages">
          Về danh sách tin nhắn
        </Link>
      </section>
    )
  return (
    <section className="chat-thread" aria-label="Khung hội thoại">
      <header className="chat-thread-header">
        <Link to="/messages" className="chat-back text-link">
          Tất cả hội thoại
        </Link>
        <h2>{conversation?.title || 'Hội thoại'}</h2>
        <p>
          {conversation?.kind === 'group'
            ? 'Hội thoại nhóm'
            : 'Trao đổi trực tiếp'}
        </p>
      </header>
      {query.isError ? (
        <div role="alert" className="chat-state">
          <p>{groupError(query.error)}</p>
          <button onClick={() => void query.refetch()}>Tải lại tin nhắn</button>
        </div>
      ) : query.isPending ? (
        <p role="status" className="chat-state">
          Đang tải tin nhắn…
        </p>
      ) : (
        <div
          ref={scroller}
          className="chat-scroll"
          role="log"
          aria-label="Tin nhắn trong hội thoại"
          aria-live="polite"
          tabIndex={0}
          onScroll={(e) => {
            const element = e.currentTarget,
              bottom =
                element.scrollHeight -
                  element.scrollTop -
                  element.clientHeight <
                80
            following.current = bottom
            setAtBottom(bottom)
            if (bottom || atBottom) setSeen(last)
          }}
        >
          {!items?.length ? (
            <p className="chat-state">
              Chưa có tin nhắn. Bắt đầu cuộc trò chuyện tại đây.
            </p>
          ) : (
            <ol className="chat-message-list">
              {items.map((m) => (
                <MessageBubble
                  key={m.id}
                  message={m}
                  mine={m.sender.id === me.data?.user.id}
                />
              ))}
            </ol>
          )}
        </div>
      )}
      {!atBottom && last > seen && (
        <button
          className="chat-new-messages button secondary"
          onClick={() => {
            following.current = true
            setAtBottom(true)
            setSeen(last)
            const el = scroller.current
            if (el) el.scrollTop = el.scrollHeight
          }}
        >
          Có tin mới
        </button>
      )}
    </section>
  )
}
