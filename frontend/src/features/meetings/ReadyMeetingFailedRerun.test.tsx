import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, expect, it, vi } from 'vitest'
import { MeetingDetailPage } from '../../pages/MeetingDetailPage'
import { MeetingListPage } from '../../pages/MeetingListPage'
import { DemoStore } from './DemoStore'
import { handlers, resetMockMeetings } from '../../mocks/handlers'
import * as download from '../export/download'
import meetingFixture from '../../../../contracts/fixtures/api/meeting_processing.json'
import transcript from '../../../../contracts/fixtures/api/transcript_ready.json'
import summary from '../../../../contracts/fixtures/api/summary_ready.json'
import jobFixture from '../../../../contracts/fixtures/api/job_retry_scheduled.json'
import user from '../../../../contracts/fixtures/api/user_me.json'

const server = setupServer(...handlers)
const clients: QueryClient[] = []
const job = {
  ...jobFixture,
  status: 'failed',
  stage: 'preprocess',
  from_stage: 'preprocess',
  next_run_at: null,
  error: {
    code: 'AUDIO_NOT_FOUND',
    message: 'CANARY_RAW',
    retryable: false,
    stage: 'preprocess',
  },
  stages: { ...jobFixture.stages, preprocess: 'failed' },
}
const meeting = {
  ...meetingFixture,
  status: 'ready',
  latest_job_id: job.id,
  latest_job: job,
}
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(async () => {
  cleanup()
  for (const client of clients.splice(0)) {
    await client.cancelQueries()
    client.clear()
  }
  server.resetHandlers()
  resetMockMeetings()
  vi.restoreAllMocks()
})
afterAll(() => server.close())
function setup(path: string) {
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
  server.use(
    http.get('*/api/v1/meetings/:id', () => HttpResponse.json(meeting)),
    http.get('*/api/v1/jobs/:id', () => HttpResponse.json(job)),
    http.get('*/api/v1/meetings/:id/transcript', () =>
      HttpResponse.json(transcript),
    ),
    http.get('*/api/v1/meetings/:id/summary', () => HttpResponse.json(summary)),
    http.get('*/api/v1/meetings', () =>
      HttpResponse.json({ items: [meeting], page: 1, page_size: 10, total: 1 }),
    ),
  )
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  })
  client.setQueryData(['me'], user)
  clients.push(client)
  render(
    <QueryClientProvider client={client}>
      <DemoStore>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route
              path="/meetings/:meetingId"
              element={<MeetingDetailPage />}
            />
            <Route path="/meetings" element={<MeetingListPage />} />
          </Routes>
        </MemoryRouter>
      </DemoStore>
    </QueryClientProvider>,
  )
}
it('FE-20/19: ready meeting with failed latest rerun keeps transcript, summary and working export', async () => {
  const save = vi.spyOn(download, 'saveExport').mockImplementation(() => {})
  setup(`/meetings/${meeting.id}`)
  const progress = await screen.findByRole('region', {
    name: 'Tiến độ xử lý cuộc họp',
  })
  await waitFor(() =>
    expect(within(progress).getByRole('status')).toHaveTextContent(
      'Xử lý thất bại',
    ),
  )
  expect(within(progress).getByRole('alert')).toHaveTextContent(
    'Không tìm thấy tệp audio của cuộc họp.',
  )
  expect(within(progress).getByRole('alert')).not.toHaveTextContent(
    'CANARY_RAW',
  )
  expect(
    within(screen.getByRole('region', { name: 'Transcript' })).getByText(
      transcript.segments[0].text,
    ),
  ).toBeVisible()
  expect(await screen.findByText(summary.content.overview)).toBeVisible()
  const exportButton = screen.getByRole('button', { name: 'Xuất biên bản' })
  expect(exportButton).toBeEnabled()
  const actor = userEvent.setup()
  await actor.click(exportButton)
  await actor.click(screen.getByRole('button', { name: 'Dữ liệu (.json)' }))
  await waitFor(() => expect(save).toHaveBeenCalledOnce())
})
it('FE-20/19: list uses meeting ready status instead of latest failed job status', async () => {
  setup('/meetings')
  const title = await screen.findByText(meeting.title)
  const row = title.closest('a')!
  expect(within(row).getByText('Đã hoàn thành')).toBeVisible()
  expect(within(row).queryByText('Xử lý thất bại')).not.toBeInTheDocument()
})
