import { useState } from 'react'
import type { MeetingList } from '../../api/client'
import { isActiveJob } from './jobStatus'

function rerunning(item: MeetingList['items'][number]) {
  return (
    (item.status === 'ready' || item.status === 'partial') &&
    isActiveJob(item.latest_job_status)
  )
}

export function useListAnnouncement(
  data: MeetingList | undefined,
  scope: string,
  placeholder: boolean,
) {
  const [observed, setObserved] = useState({ data, scope, message: '' })
  // FE-16: so snapshot đã render; không báo lại khi poll trả cùng nhãn hoặc khi đổi bộ lọc.
  if (!placeholder && (data !== observed.data || scope !== observed.scope)) {
    const previous = new Map(
      observed.data?.items.map((item) => [item.id, item]),
    )
    const ended =
      data && scope === observed.scope
        ? data.items.filter((item) => {
            const old = previous.get(item.id)
            return old && rerunning(old) && !isActiveJob(item.latest_job_status)
          })
        : []
    const started = data?.items.some((item) => {
      const old = previous.get(item.id)
      return old && !rerunning(old) && rerunning(item)
    })
    const message = ended.length
      ? ended
          .map(
            (item) =>
              `${item.title} ${item.latest_job_status === 'succeeded' ? 'đã xử lý lại xong' : 'đã kết thúc lần xử lý lại'}.`,
          )
          .join(' ')
      : scope !== observed.scope || started
        ? ''
        : observed.message
    setObserved({ data, scope, message })
    return message
  }
  return observed.message
}
