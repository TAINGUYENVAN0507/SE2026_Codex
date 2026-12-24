import { MeetingCard } from './MeetingCard'
import type { ChatMessage } from '../../api/client'
import { meetingClock } from '../meetings/dateTime'
export function MessageBubble({
  message,
  mine,
}: {
  message: ChatMessage
  mine: boolean
}) {
  return (
    <li
      className={'chat-message' + (mine ? ' mine' : '')}
      data-message-id={message.id}
    >
      <div className="chat-message-meta">
        <strong>{message.sender.display_name}</strong>
        <time dateTime={message.created_at}>
          {meetingClock(message.created_at)}
        </time>
      </div>
      <div
        className={
          'chat-message-content' +
          (message.kind === 'meeting' ? ' meeting-content' : '')
        }
      >
        {message.kind === 'text' ? (
          <p>{message.body}</p>
        ) : message.meeting ? (
          <MeetingCard card={message.meeting} />
        ) : (
          <p>Không còn được chia sẻ</p>
        )}
      </div>
    </li>
  )
}
