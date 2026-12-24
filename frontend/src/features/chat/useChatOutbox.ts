import { randomId } from '../native/randomId'
import { useEffect, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import {
  sendConversationMessage,
  type ChatMessageCreate,
} from '../../api/client'
import { ApiError } from '../../api/errors'
import { groupError } from '../groups/feedback'
import { mergeMessages, type MessageWindow } from './messageWindow'
export interface PendingChatMessage {
  payload: ChatMessageCreate
  created_at: string
  status: 'sending' | 'failed'
  error: string
}
export function useChatOutbox(
  id: string,
  enabled = true,
  canUse: () => boolean = () => true,
) {
  const client = useQueryClient(),
    active = useRef(new Map<string, AbortController>()),
    alive = useRef(true)
  const [items, setItems] = useState<PendingChatMessage[]>([]),
    [until, setUntil] = useState(0),
    [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const requests = active.current
    alive.current = enabled
    if (!enabled) {
      for (const controller of requests.values()) controller.abort()
      requests.clear()
    }
    return () => {
      alive.current = false
      for (const controller of requests.values()) controller.abort()
      requests.clear()
    }
  }, [enabled])
  useEffect(() => {
    if (!until) return
    const timer = window.setInterval(() => {
      const time = Date.now()
      setNow(time)
      if (time >= until) window.clearInterval(timer)
    }, 500)
    return () => window.clearInterval(timer)
  }, [until])
  async function dispatch(item: PendingChatMessage) {
    if (!enabled || !canUse() || active.current.size || Date.now() < until)
      return false
    const controller = new AbortController(),
      key = item.payload.client_message_id
    active.current.set(key, controller)
    setItems((previous) =>
      previous.map((p) =>
        p.payload.client_message_id === key
          ? { ...p, status: 'sending', error: '' }
          : p,
      ),
    )
    try {
      await client.cancelQueries({ queryKey: ['chat-messages', id] })
      const message = await sendConversationMessage(
        id,
        item.payload,
        controller.signal,
      )
      if (!alive.current || !canUse()) return false
      client.setQueryData<MessageWindow>(['chat-messages', id], (previous) => ({
        items: mergeMessages(previous?.items || [], [message]),
        hasOlder: previous?.hasOlder || false,
      }))
      setItems((previous) =>
        previous.filter((p) => p.payload.client_message_id !== key),
      )
      void client.invalidateQueries({ queryKey: ['conversations'] })
      if (item.payload.meeting_id) {
        void client.invalidateQueries({
          queryKey: ['shares', item.payload.meeting_id],
        })
        void client.invalidateQueries({ queryKey: ['meetings'] })
      }
      return true
    } catch (cause) {
      if (!alive.current || !canUse() || controller.signal.aborted) return false
      if (cause instanceof ApiError && cause.code === 'RATE_LIMITED') {
        // Fallback 60 giây là cửa sổ rate limit khởi tạo trong hợp đồng FE-22.
        const time = Date.now()
        setNow(time)
        setUntil(time + Math.max(1000, cause.retryAfterMs ?? 60_000))
      }
      setItems((previous) =>
        previous.map((p) =>
          p.payload.client_message_id === key
            ? { ...p, status: 'failed', error: groupError(cause) }
            : p,
        ),
      )
      if (cause instanceof ApiError && cause.status === 404)
        void client.invalidateQueries({ queryKey: ['chat-messages', id] })
      return false
    } finally {
      active.current.delete(key)
    }
  }
  async function send(content: Omit<ChatMessageCreate, 'client_message_id'>) {
    if (!enabled || !canUse() || active.current.size || Date.now() < until)
      return false
    const failed = items.find(
      (p) =>
        p.status === 'failed' &&
        p.payload.body === content.body &&
        p.payload.meeting_id === content.meeting_id,
    )
    if (failed) return dispatch(failed)
    const item: PendingChatMessage = {
      payload: { ...content, client_message_id: randomId() },
      created_at: new Date().toISOString(),
      status: 'sending',
      error: '',
    }
    setItems((previous) => [...previous, item])
    return dispatch(item)
  }
  return {
    items,
    send,
    retry: dispatch,
    busy: items.some((p) => p.status === 'sending'),
    retrySeconds: Math.max(0, Math.ceil((until - now) / 1000)),
  }
}
