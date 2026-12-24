import { useEffect, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { listConversationMessages } from '../../api/client'
import { ApiError } from '../../api/errors'
import { groupError } from '../groups/feedback'
import {
  MESSAGE_PAGE_SIZE,
  mergeMessages,
  type MessageWindow,
} from './messageWindow'
export function useOlderMessages(
  id: string,
  enabled = true,
  canUse: () => boolean = () => true,
) {
  const client = useQueryClient(),
    active = useRef<AbortController | null>(null)
  const [busy, setBusy] = useState(false),
    [error, setError] = useState('')
  useEffect(() => {
    if (!enabled) active.current?.abort()
    return () => active.current?.abort()
  }, [enabled])
  async function load(prepare: () => void) {
    const key = ['chat-messages', id],
      previous = client.getQueryData<MessageWindow>(key)
    if (
      !enabled ||
      !canUse() ||
      active.current ||
      !previous?.hasOlder ||
      !previous.items.length
    )
      return
    const controller = new AbortController()
    active.current = controller
    prepare()
    setBusy(true)
    setError('')
    try {
      await client.cancelQueries({ queryKey: key })
      const result = await listConversationMessages(
        id,
        { before: previous.items[0].seq, limit: MESSAGE_PAGE_SIZE },
        controller.signal,
      )
      if (controller.signal.aborted || !canUse()) return false
      client.setQueryData<MessageWindow>(key, (current) => ({
        items: mergeMessages(result.items, current?.items || previous.items),
        hasOlder: result.items.length === MESSAGE_PAGE_SIZE,
      }))
      return true
    } catch (cause) {
      if (controller.signal.aborted || !canUse()) return false
      setError(groupError(cause))
      if (cause instanceof ApiError && cause.status === 404)
        void client.invalidateQueries({ queryKey: key })
      return false
    } finally {
      active.current = null
      if (!controller.signal.aborted) setBusy(false)
    }
  }
  return { load, busy, error }
}
