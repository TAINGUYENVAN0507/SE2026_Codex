import { Fragment } from 'react'
import { dayLabel, meetingClock, meetingDay } from '../meetings/dateTime'
import { usePhone } from '../../components/usePhone'
import { useReadMarker } from './useReadMarker'
import { SendMeetingButton } from './SendMeetingButton'
import { useOlderMessages } from './useOlderMessages'
import { ChatComposer } from './ChatComposer'
import { useChatOutbox } from './useChatOutbox'
import { PendingBubble } from './PendingBubble'
import { useUnsavedDraft } from '../meetings/useUnsavedDraft'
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
  presetMeetingId,
}: {
  id: string
  conversation?: ConversationData
  presetMeetingId?: string
}) {
  const phone = usePhone()
  const { lost, canUse } = useChatAccessLoss(id)
  const outbox = useChatOutbox(id, !lost, canUse),
    older = useOlderMessages(id, !lost, canUse)
  const [draft, setDraft] = useState('')
  useUnsavedDraft(Boolean(draft.trim()) || outbox.items.length > 0)
  const query = useMessagesQuery(id, !lost, outbox.busy || older.busy),
    me = useMe()
  const anchor = useRef<{ height: number; top: number } | null>(null)
  const scroller = useRef<HTMLDivElement>(null),
    following = useRef(true)
  const [atBottom, setAtBottom] = useState(true),
    [seen, setSeen] = useState(0)
  const items = query.data?.items,
    last = items?.at(-1)?.seq || 0
  const read = useReadMarker({
    id,
    seq: last,
    following: atBottom,
    region: scroller,
    enabled: !lost && query.isSuccess,
    revision: items,
  })
  useLayoutEffect(() => {
    const element = scroller.current
    if (!element) return
    if (anchor.current) {
      element.scrollTop =
        anchor.current.top + element.scrollHeight - anchor.current.height
      anchor.current = null
    } else if (following.current) element.scrollTop = element.scrollHeight
  }, [items, outbox.items])
  useLayoutEffect(() => {
    const element = scroller.current
    if (!element || typeof ResizeObserver === 'undefined') return
    // Ô soạn và thông báo có thể đổi chiều cao mà danh sách tin không đổi.
    const observer = new ResizeObserver(() => {
      if (following.current) element.scrollTop = element.scrollHeight
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [query.isSuccess])
  function loadOlder() {
    let prepared = false
    void older
      .load(() => {
        const element = scroller.current
        if (element) {
          prepared = true
          anchor.current = {
            height: element.scrollHeight,
            top: element.scrollTop,
          }
        }
      })
      .then((ok) => {
        if (ok === false && prepared) anchor.current = null
      })
  }
  if (lost)
    return (
      <section className="chat-empty" aria-label="Khung hội thoại">
        <h1>Không tìm thấy hội thoại</h1>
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
        <h1>{conversation?.title || 'Hội thoại'}</h1>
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
            if (element.scrollTop < 40 && query.data?.hasOlder && !older.busy)
              loadOlder()
          }}
        >
          {query.data?.hasOlder && (
            <button
              className="chat-load-older"
              disabled={older.busy}
              onClick={loadOlder}
            >
              {older.busy ? 'Đang tải tin cũ…' : 'Tải tin cũ'}
            </button>
          )}
          {older.error && (
            <p className="chat-history-error" role="alert">
              {older.error}
            </p>
          )}
          {!items?.length && !outbox.items.length ? (
            <p className="chat-state">
              Chưa có tin nhắn. Bắt đầu cuộc trò chuyện tại đây.
            </p>
          ) : (
            <ol
              className="chat-message-list"
              data-direct={conversation?.kind === 'direct'}
            >
              {items?.map((m, index) => {
                const previous = items[index - 1]
                const showTime =
                  phone &&
                  (!previous ||
                    Date.parse(m.created_at) -
                      Date.parse(previous.created_at) >=
                      1800000 ||
                    meetingDay(m.created_at) !==
                      meetingDay(previous.created_at))
                return (
                  <Fragment key={m.id}>
                    {showTime && (
                      <li className="chat-time">
                        <time dateTime={m.created_at}>
                          {dayLabel(meetingDay(m.created_at))},{' '}
                          {meetingClock(m.created_at)}
                        </time>
                      </li>
                    )}
                    <MessageBubble
                      message={m}
                      mine={m.sender.id === me.data?.user.id}
                    />
                  </Fragment>
                )
              })}
              {outbox.items.map((p) => (
                <PendingBubble
                  key={p.payload.client_message_id}
                  item={p}
                  disabled={outbox.busy || outbox.retrySeconds > 0}
                  retry={() =>
                    void outbox.retry(p).then((ok) => {
                      if (ok && p.payload.body)
                        setDraft((value) =>
                          value.trim() === p.payload.body ? '' : value,
                        )
                    })
                  }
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
      {read.error && (
        <div className="chat-read-error" role="alert">
          <p>{read.error}</p>
          <button className="text-link" onClick={read.retry}>
            Đánh dấu đã đọc lại
          </button>
        </div>
      )}
      <ChatComposer
        value={draft}
        onChange={setDraft}
        busy={outbox.busy}
        retrySeconds={outbox.retrySeconds}
        disabled={!query.isSuccess}
        onSubmit={() => {
          const body = draft.trim()
          void outbox.send({ body }).then((ok) => {
            if (ok) setDraft((value) => (value.trim() === body ? '' : value))
          })
        }}
      >
        <SendMeetingButton
          send={(meetingId) => outbox.send({ meeting_id: meetingId })}
          busy={outbox.busy}
          retrySeconds={outbox.retrySeconds}
          disabled={!query.isSuccess}
          presetMeetingId={presetMeetingId}
        />
      </ChatComposer>
    </section>
  )
}
