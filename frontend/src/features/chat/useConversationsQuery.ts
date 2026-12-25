import { useQuery } from '@tanstack/react-query'
import { listConversations } from '../../api/client'
import { usePageVisible } from './usePageVisible'
// FE-22: chu kỳ ban đầu theo thiết kế; tab ẩn không gửi thêm request định kỳ.
export const CONVERSATION_POLL_MS = 15_000
export function useConversationsQuery() {
  const visible = usePageVisible()
  return useQuery({
    queryKey: ['conversations'],
    queryFn: ({ signal }) => listConversations(signal),
    // Mở trang là hỏi lại ngay, không đợi tới chu kỳ sau mới thấy tin vừa tới.
    staleTime: 0,
    refetchInterval: visible ? CONVERSATION_POLL_MS : false,
    retry: false,
  })
}
