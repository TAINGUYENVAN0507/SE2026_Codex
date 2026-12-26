import { useMeetingAccessLoss } from '../features/sharing/useMeetingAccessLoss'
import { NotFoundPage } from './NotFoundPage'
import { ApiError } from '../api/errors'
import { ArrowLeftIcon } from '@phosphor-icons/react/dist/csr/ArrowLeft'
import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { getMeeting } from '../api/client'
import { JobStatusCard } from '../features/jobs/JobStatusCard'
import { LoadingSkeleton } from '../components/LoadingSkeleton'

export function MeetingProcessingPage() {
  const { meetingId = '' } = useParams()
  const accessLost = useMeetingAccessLoss(meetingId)
  const meeting = useQuery({
    queryKey: ['meeting', meetingId],
    enabled: !accessLost,
    queryFn: () => getMeeting(meetingId),
    refetchInterval: (query) =>
      query.state.data?.access === 'viewer' ? 5000 : false,
  })
  const jobId = meeting.data?.latest_job_id || meeting.data?.latest_job?.id
  if (
    accessLost ||
    (meeting.error instanceof ApiError && meeting.error.status === 404)
  )
    return <NotFoundPage meeting />
  return (
    <main className="processing-page">
      <Link className="processing-back" to={`/meetings/${meetingId}`}>
        <ArrowLeftIcon size={18} /> Về nội dung cuộc họp
      </Link>
      <header className="processing-intro">
        <span className="processing-logo phone-only" />
        <h1>Tiến độ xử lý</h1>
        {meeting.data && <p>{meeting.data.title}</p>}
      </header>
      {meeting.isPending ? (
        <LoadingSkeleton kind="transcript" label="Đang tải tiến độ xử lý…" />
      ) : meeting.isError ? (
        <p role="alert">Không tải được cuộc họp. Hãy quay lại và thử lại.</p>
      ) : jobId ? (
        <JobStatusCard jobId={jobId} />
      ) : (
        <p role="status">Cuộc họp chưa có yêu cầu xử lý.</p>
      )}
      <Link className="phone-only to-library" to="/meetings">
        Về thư viện
      </Link>
      <p className="processing-help">
        {meeting.data?.access === 'viewer'
          ? 'Bạn có thể rời trang này. Hệ thống tiếp tục xử lý; transcript đã có vẫn đọc được.'
          : 'Bạn có thể rời trang này. Hệ thống tiếp tục xử lý và lưu kết quả; phần transcript đã có vẫn đọc và chỉnh sửa được.'}
      </p>
      <Link className="button primary" to={`/meetings/${meetingId}`}>
        Mở nội dung cuộc họp
      </Link>
    </main>
  )
}
