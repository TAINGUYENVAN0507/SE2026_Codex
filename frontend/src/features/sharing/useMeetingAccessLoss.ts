import { useEffect, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { ApiError } from '../../api/errors'
const resources = new Set(['meeting', 'transcript', 'summary', 'action-items'])
export function useMeetingAccessLoss(meetingId: string) {
  const handled = useRef<string | null>(null)
  const client = useQueryClient(),
    [lost, setLost] = useState<string | null>(null)
  useEffect(
    () =>
      client.getQueryCache().subscribe((event) => {
        if (event.type !== 'updated') return
        const { query } = event,
          error = query.state.error
        if (
          query.queryKey[1] !== meetingId ||
          !resources.has(String(query.queryKey[0])) ||
          !(error instanceof ApiError) ||
          error.status !== 404 ||
          !['MEETING_NOT_FOUND', 'NOT_FOUND'].includes(error.code)
        )
          return
        if (handled.current === meetingId) return
        handled.current = meetingId
        setLost(meetingId)
        // Không để snapshot của cuộc họp đã bị thu hồi còn trong cache ở các tab nội dung.
        queueMicrotask(() => {
          const predicate = ({ queryKey }: { queryKey: readonly unknown[] }) =>
            queryKey[1] === meetingId && resources.has(String(queryKey[0]))
          void client.cancelQueries({ predicate })
          client.removeQueries({ predicate })
          void client.invalidateQueries({ queryKey: ['meetings'] })
        })
      }),
    [client, meetingId],
  )
  return lost === meetingId
}
