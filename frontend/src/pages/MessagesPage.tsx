import { ChatThread } from '../features/chat/ChatThread'
import { NewConversationButton } from '../features/chat/NewConversationButton'
import { useParams, useLocation } from 'react-router-dom'
import { Topbar } from '../components/Topbar'
import { useConversationsQuery } from '../features/chat/useConversationsQuery'
import { ConversationList } from '../features/chat/ConversationList'
import { groupError } from '../features/groups/feedback'
export function MessagesPage() {
  const { conversationId } = useParams()
  const location = useLocation(),
    state = location.state as { meetingId?: unknown } | null
  const meetingId =
    typeof state?.meetingId === 'string' ? state.meetingId : undefined
  const query = useConversationsQuery()
  return (
    <div className="chat-app">
      <Topbar />
      <main className="chat-page" data-thread={Boolean(conversationId)}>
        <aside className="chat-directory" aria-label="Hội thoại">
          <div className="chat-directory-heading">
            {conversationId ? <h2>Tin nhắn</h2> : <h1>Tin nhắn</h1>}
            <NewConversationButton />
          </div>
          <h2 className="phone-only recent-heading">Gần đây</h2>
          {query.isPending ? (
            <p className="chat-state" role="status">
              Đang tải hội thoại…
            </p>
          ) : query.isError ? (
            <div className="chat-state" role="alert">
              <p>{groupError(query.error)}</p>
              <button onClick={() => void query.refetch()}>Thử lại</button>
            </div>
          ) : !query.data.items.length ? (
            <div className="chat-state">
              <h2>Chưa có hội thoại</h2>
              <p>Mở tin nhắn mới bằng email đã đăng ký hoặc từ trang Nhóm.</p>
            </div>
          ) : (
            <ConversationList items={query.data.items} meetingId={meetingId} />
          )}
        </aside>
        {conversationId ? (
          <ChatThread
            key={conversationId}
            id={conversationId}
            presetMeetingId={meetingId}
            conversation={query.data?.items.find(
              (c) => c.id === conversationId,
            )}
          />
        ) : (
          <section className="chat-empty" aria-label="Khung hội thoại">
            <h2>
              {meetingId
                ? 'Gửi cuộc họp vào hội thoại'
                : 'Cuộc trò chuyện của bạn'}
            </h2>
            <p>Chọn một người hoặc nhóm để bắt đầu trao đổi.</p>
          </section>
        )}
      </main>
    </div>
  )
}
