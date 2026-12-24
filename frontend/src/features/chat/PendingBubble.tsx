import type { PendingChatMessage } from './useChatOutbox'
export function PendingBubble({
  item,
  retry,
  disabled,
}: {
  item: PendingChatMessage
  retry: () => void
  disabled: boolean
}) {
  return (
    <li className="chat-message mine pending-message">
      <div className="chat-message-content">
        <p>{item.payload.body || 'Đang gửi một cuộc họp'}</p>
      </div>
      {item.status === 'sending' ? (
        <p className="chat-send-state" role="status">
          Đang gửi
        </p>
      ) : (
        <div className="chat-send-state">
          <p role="alert">{item.error}</p>
          <button className="text-link" disabled={disabled} onClick={retry}>
            Gửi lại
          </button>
        </div>
      )}
    </li>
  )
}
