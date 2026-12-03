import type { QueryClient } from '@tanstack/react-query'

// Hai bảng cùng thấy một job kết thúc: dùng chung một lượt đọc kết quả.
export function refreshJobResults(
  client: QueryClient,
  meetingId: string,
  jobId: string,
) {
  return client.fetchQuery({
    queryKey: ['job-results', meetingId, jobId],
    staleTime: Infinity,
    queryFn: async () => {
      await Promise.all(
        ['meeting', 'transcript', 'summary'].map((name) =>
          client.invalidateQueries(
            { queryKey: [name, meetingId] },
            { cancelRefetch: false },
          ),
        ),
      )
      await client.invalidateQueries(
        { queryKey: ['meetings'] },
        { cancelRefetch: false },
      )
      return true
    },
  })
}
