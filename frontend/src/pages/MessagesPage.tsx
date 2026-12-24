import { NewConversationButton } from '../features/chat/NewConversationButton'
import { useParams } from 'react-router-dom'
import { Topbar } from '../components/Topbar'
import { useConversationsQuery } from '../features/chat/useConversationsQuery'
import { ConversationList } from '../features/chat/ConversationList'
import { groupError } from '../features/groups/feedback'
export function MessagesPage() {
  const { conversationId } = useParams()
  const query = useConversationsQuery()
  return (
    <div className="chat-app">
      <Topbar />
      <main className="chat-page" data-thread={Boolean(conversationId)}>
        <aside className="chat-directory" aria-label="Hội thoại">
          <div className="chat-directory-heading">
            <h1>Tin nhắn</h1>
            <NewConversationButton />
          </div>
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
            <ConversationList items={query.data.items} />
          )}
        </aside>
        <section className="chat-empty" aria-label="Khung hội thoại">
          <h2>
            {conversationId
              ? query.data?.items.find((c) => c.id === conversationId)?.title ||
                'Hội thoại'
              : 'Cuộc trò chuyện của bạn'}
          </h2>
          <p>Chọn hội thoại để trao đổi về cuộc họp.</p>
        </section>
      </main>
    </div>
  )
}
