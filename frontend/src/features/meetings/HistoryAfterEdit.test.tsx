import { useState } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  cleanup,
  render,
  screen,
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
import tasks from '../../../../contracts/fixtures/api/action_items.json'
import { NotesPanel, type NotesTab } from './NotesPanel'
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
function Panel({ initial = 'summary' }: { initial?: NotesTab }) {
  const [tab, setTab] = useState<NotesTab>(initial)
  return (
    <NotesPanel
      meeting={meeting}
      remote
      tab={tab}
      setTab={setTab}
      onSeek={() => {}}
      onUpdate={() => {}}
    />
  )
}
it('A07: creating a task should refresh a previously viewed history tab', async () => {
  let changed = false
  server.use(
    http.get('*/api/v1/meetings/:id/edits', () =>
      HttpResponse.json({
        items: [],
        page: 1,
        page_size: 10,
        total: changed ? 1 : 0,
      }),
    ),
    http.post('*/api/v1/meetings/:id/action-items', async () => {
      changed = true
      return HttpResponse.json(
        { ...tasks.items[0], id: 'new-task', description: 'Việc vừa tạo' },
        { status: 201 },
      )
    }),
  )
  mount(<Panel initial="history" />, 30000)
  const u = userEvent.setup()
  await screen.findByText('Trang 1 · 0 thay đổi')
  await u.click(screen.getByRole('button', { name: 'Công việc', exact: true }))
  fireEvent.change(
    await screen.findByRole('textbox', { name: 'Thêm nội dung' }),
    { target: { value: 'Việc vừa tạo' } },
  )
  await u.click(screen.getByRole('button', { name: 'Thêm công việc' }))
  await waitFor(() =>
    expect(screen.getByRole('textbox', { name: 'Thêm nội dung' })).toHaveValue(
      '',
    ),
  )
  await u.click(screen.getByRole('button', { name: 'Lịch sử', exact: true }))
  await screen.findByRole('region', { name: 'Lịch sử chỉnh sửa' })
  expect(
    screen.getByRole('region', { name: 'Lịch sử chỉnh sửa' }),
  ).toHaveTextContent('1 thay đổi')
})
