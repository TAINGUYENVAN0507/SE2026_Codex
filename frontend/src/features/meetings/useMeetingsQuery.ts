import { isActiveJob } from './jobStatus'
import { useQuery } from '@tanstack/react-query'
import { listMeetings, type MeetingDetail } from '../../api/client'

// Người khác chia sẻ hoặc thu hồi lúc nào cũng được, và app điện thoại không có nút tải lại.
const SHARED_POLL_MS = 15_000

export function useMeetingsQuery({
  page,
  status,
  q = '',
  scope = 'owned',
}: {
  page: number
  status?: MeetingDetail['status']
  q?: string
  scope?: 'owned' | 'shared'
}) {
  return useQuery({
    queryKey: ['meetings', page, status, q, scope],
    queryFn: () => listMeetings(page, status, q, scope),
    // FE-04: giữ dữ liệu khi đổi trang, không mang kết quả của bộ lọc/từ khóa cũ sang.
    placeholderData: (previousData, previousQuery) =>
      previousQuery?.queryKey[2] === status &&
      previousQuery?.queryKey[3] === q &&
      previousQuery?.queryKey[4] === scope
        ? previousData
        : undefined,
    staleTime: 0,
    refetchInterval: (query) =>
      query.state.data?.items.some(
        (meeting) =>
          meeting.status === 'queued' ||
          meeting.status === 'processing' ||
          isActiveJob(meeting.latest_job_status),
      )
        ? 5_000
        : scope === 'shared'
          ? SHARED_POLL_MS
          : false,
  })
}
