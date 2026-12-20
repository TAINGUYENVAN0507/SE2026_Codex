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
function deferred<T = void>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>((done) => {
    resolve = done
  })
  return { promise, resolve }
}
it('A03: an old task save must not close the second task editor', async () => {
  const wait = deferred()
  let received = false
  server.use(
    http.patch('*/api/v1/meetings/:id/action-items/:item', async () => {
      received = true
      await wait.promise
      return HttpResponse.json({
        ...tasks.items[0],
        description: 'Bản đang lưu A',
        version: 2,
      })
    }),
  )
  mount(<RemoteTasks meeting={meeting} onSeek={() => {}} />)
  const u = userEvent.setup()
  await u.click(
    await screen.findByRole('button', {
      name: `Sửa công việc ${tasks.items[0].id}`,
    }),
  )
  fireEvent.change(screen.getByRole('textbox', { name: 'Sửa nội dung' }), {
    target: { value: 'Bản đang lưu A' },
  })
  await u.click(screen.getByRole('button', { name: 'Lưu công việc' }))
  await waitFor(() => expect(received).toBe(true))
  expect(
    screen.getByRole('button', { name: `Sửa công việc ${tasks.items[1].id}` }),
  ).toBeDisabled()
  expect(screen.getByRole('textbox', { name: 'Sửa nội dung' })).toBeDisabled()
  expect(
    screen.getByRole('button', { name: 'Hủy', exact: true }),
  ).toBeDisabled()
  await act(async () => wait.resolve())
  await waitFor(() =>
    expect(screen.queryByRole('button', { name: 'Lưu công việc' })).toBeNull(),
  )
  expect(
    screen.getByRole('button', { name: `Sửa công việc ${tasks.items[1].id}` }),
  ).toBeEnabled()
})
