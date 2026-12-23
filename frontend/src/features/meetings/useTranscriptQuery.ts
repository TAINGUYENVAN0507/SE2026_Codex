import { useQuery } from '@tanstack/react-query'
import { getTranscript } from '../../api/client'

export function useTranscriptQuery(meetingId: string, enabled = true) {
  return useQuery({
    queryKey: ['transcript', meetingId],
    queryFn: () => getTranscript(meetingId),
    enabled: enabled && Boolean(meetingId),
    refetchInterval: (query) =>
      query.state.data?.status === 'pending' ? 5_000 : false,
  })
}
