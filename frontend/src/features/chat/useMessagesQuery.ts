import { refreshMeetingCards } from './refreshMeetingCards'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { listConversationMessages } from '../../api/client'
import {
  mergeMessages,
  MESSAGE_PAGE_SIZE,
  type MessageWindow,
} from './messageWindow'
import { usePageVisible } from './usePageVisible'
export const MESSAGE_POLL_MS = 3_000
export function useMessagesQuery(
  id: string,
  enabled = true,
  pausePolling = false,
) {
  const client = useQueryClient(),
    visible = usePageVisible()
  return useQuery({
    queryKey: ['chat-messages', id],
    enabled,
    retry: false,
    queryFn: async ({ signal }): Promise<MessageWindow> => {
      const previous = client.getQueryData<MessageWindow>(['chat-messages', id])
      const result = await listConversationMessages(
        id,
        {
          ...(previous?.items.length
            ? { after: previous.items.at(-1)!.seq }
            : {}),
          limit: MESSAGE_PAGE_SIZE,
        },
        signal,
      )
      return {
        items: previous
          ? await refreshMeetingCards(
              id,
              mergeMessages(previous.items, result.items),
              signal,
            )
          : mergeMessages(result.items),
        hasOlder:
          previous?.hasOlder ?? result.items.length === MESSAGE_PAGE_SIZE,
      }
    },
    refetchInterval: visible && !pausePolling ? MESSAGE_POLL_MS : false,
  })
}
