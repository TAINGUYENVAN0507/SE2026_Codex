import { useCallback, useEffect, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { ApiError } from '../../api/errors'
export function useChatAccessLoss(id: string) {
  const client = useQueryClient(),
    handled = useRef(false),
    [lost, setLost] = useState(false)
  useEffect(
    () =>
      client.getQueryCache().subscribe((event) => {
        if (event.type !== 'updated' || handled.current) return
        const { query } = event,
          error = query.state.error
        if (
          query.queryKey[0] !== 'chat-messages' ||
          query.queryKey[1] !== id ||
          !(error instanceof ApiError) ||
          error.status !== 404
        )
          return
        handled.current = true
        setLost(true)
        queueMicrotask(() => {
          void client.cancelQueries({ queryKey: ['chat-messages', id] })
          client.removeQueries({ queryKey: ['chat-messages', id] })
          void client.invalidateQueries({ queryKey: ['conversations'] })
        })
      }),
    [client, id],
  )
  const canUse = useCallback(() => !handled.current, [])
  return { lost, canUse }
}
