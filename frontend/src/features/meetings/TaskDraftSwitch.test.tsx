import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, fireEvent } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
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
import { RemoteTasks } from './RemoteTasks'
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
it('A02: opening a second task should not silently replace the first task draft', async () => {
  mount(<RemoteTasks meeting={meeting} onSeek={() => {}} />)
  const u = userEvent.setup()
  await u.click(
    await screen.findByRole('button', {
      name: `Sửa công việc ${tasks.items[0].id}`,
    }),
  )
  fireEvent.change(screen.getByRole('textbox', { name: 'Sửa nội dung' }), {
    target: { value: 'Chưa lưu của việc A' },
  })
  vi.spyOn(window, 'confirm').mockReturnValue(false)
  await u.click(
    screen.getByRole('button', { name: `Sửa công việc ${tasks.items[1].id}` }),
  )
  expect(screen.getByRole('textbox', { name: 'Sửa nội dung' })).toHaveValue(
    'Chưa lưu của việc A',
  )
})
