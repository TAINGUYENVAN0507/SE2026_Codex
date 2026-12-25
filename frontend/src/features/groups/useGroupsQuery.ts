import { useQuery } from '@tanstack/react-query'
import { listGroups } from '../../api/client'

export function useGroupsQuery() {
  return useQuery({
    queryKey: ['groups'],
    queryFn: listGroups,
    // Người khác có thể vừa thêm hoặc xóa mình khỏi nhóm: mở màn hình là hỏi lại máy chủ.
    staleTime: 0,
  })
}
