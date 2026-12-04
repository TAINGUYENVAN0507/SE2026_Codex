import type { Job } from '../../api/client'

export function isActiveJob(status: Job['status'] | null | undefined) {
  return (
    status === 'queued' || status === 'running' || status === 'retry_scheduled'
  )
}
