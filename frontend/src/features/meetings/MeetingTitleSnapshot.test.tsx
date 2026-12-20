import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  cleanup,
  render,
  screen,
  act,
  fireEvent,
  waitFor,
} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import {
  afterAll,
  afterEach,
  beforeAll,
  beforeEach,
  expect,
  it,
  vi,
} from 'vitest'
import { handlers, resetMockMeetings } from '../../mocks/handlers'
import { DemoStore } from './DemoStore'
import { apiMeetingToView } from './apiModel'
import type { MeetingDetail, TranscriptData } from '../../api/client'
import meetingFixture from '../../../../contracts/fixtures/api/meeting_processing.json'
import transcriptFixture from '../../../../contracts/fixtures/api/transcript_ready.json'
import userMe from '../../../../contracts/fixtures/api/user_me.json'
import config from '../../../../contracts/fixtures/api/config.json'
import { Route, Routes } from 'react-router-dom'
import { MeetingDetailPage } from '../../pages/MeetingDetailPage'
const server = setupServer(...handlers)
const clients: QueryClient[] = []
const meeting = apiMeetingToView(
  meetingFixture as MeetingDetail,
  transcriptFixture as TranscriptData,
)
function mount(node: React.ReactNode, fresh = 0, initialEntries = ['/']) {
  const client = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
        gcTime: 300000,
        staleTime: fresh,
        refetchOnWindowFocus: false,
      },
    },
  })
  clients.push(client)
  client.setQueryData(['me'], userMe)
  client.setQueryData(['config'], config)
  return {
    client,
    ...render(
      <QueryClientProvider client={client}>
        <DemoStore>
          <MemoryRouter initialEntries={initialEntries}>{node}</MemoryRouter>
        </DemoStore>
      </QueryClientProvider>,
    ),
  }
}
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
beforeEach(() => {
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
  vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:hardening')
  vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
})
afterEach(async () => {
  cleanup()
  for (const client of clients.splice(0)) {
    await client.cancelQueries()
    client.clear()
  }
  server.resetHandlers()
  resetMockMeetings()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})
afterAll(() => server.close())
it('A14: renaming a meeting should keep the version from opening the editor', async () => {
  const readyMeeting = {
    ...meetingFixture,
    status: 'ready',
    latest_job: null,
    latest_job_id: null,
    version: 1,
  }
  let version: number | undefined
  server.use(
    http.get('*/api/v1/meetings/:id', () => HttpResponse.json(readyMeeting)),
    http.patch('*/api/v1/meetings/:id', async ({ request }) => {
      version = ((await request.json()) as { version: number }).version
      return HttpResponse.json({ ...readyMeeting, version: 3 })
    }),
  )
  const { client: c } = mount(
    <Routes>
      <Route path="/meetings/:meetingId" element={<MeetingDetailPage />} />
    </Routes>,
    30000,
    [`/meetings/${meeting.id}`],
  )
  const u = userEvent.setup()
  await u.click(await screen.findByRole('button', { name: 'Đổi tên cuộc họp' }))
  fireEvent.change(screen.getByRole('textbox', { name: 'Tên cuộc họp' }), {
    target: { value: 'Tên nháp của tôi' },
  })
  act(() =>
    c.setQueryData(['meeting', meeting.id], {
      ...readyMeeting,
      title: 'Tên mới của tab khác',
      version: 2,
    }),
  )
  await u.click(screen.getByRole('button', { name: 'Lưu tên cuộc họp' }))
  await waitFor(() => expect(version).toBeDefined())
  expect(version).toBe(1)
})
