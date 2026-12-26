import { isActiveJob } from './jobStatus'
import { useQuery } from '@tanstack/react-query'
import { listMeetings, type MeetingDetail } from '../../api/client'

// Cuộc họp có thể tới từ app điện thoại, hoặc người khác vừa chia sẻ hay thu hồi; app không có
// nút tải lại nên danh sách tự hỏi lại dù không có gì đang chạy.
const IDLE_POLL_MS = 15_000

export function useMeetingsQuery({
  page,
  status,
  q = '',
  scope = 'owned',
}: {
  page: number
  status?: MeetingDetail['status']
  q?: string
  scope?: 'owned' | 'shared' | 'all'
}) {
  return useQuery({
    queryKey: ['meetings', page, status, q, scope],
    queryFn: async () => {
      if (scope !== 'all') return listMeetings(page, status, q, scope)
      // Hai nguồn đều xếp theo ngày tạo. Lấy đủ đến trang cần hiển thị trước khi gộp.
      async function prefix(source: 'owned' | 'shared') {
        const first = await listMeetings(1, status, q, source)
        const items = [...first.items]
        for (let i = 2; i <= page && items.length < first.total; i++) {
          const next = await listMeetings(i, status, q, source)
          if (!next.items.length) break
          items.push(...next.items)
        }
        return { ...first, items }
      }
      const [mine, shared] = await Promise.all([
        prefix('owned'),
        prefix('shared'),
      ])
      const items = [
        ...new Map(
          [...mine.items, ...shared.items].map((m) => [m.id, m]),
        ).values(),
      ]
      items.sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))
      const size = mine.page_size
      return {
        page,
        page_size: size,
        total: mine.total + shared.total,
        items: items.slice((page - 1) * size, page * size),
      }
    },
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
        : IDLE_POLL_MS,
  })
}
