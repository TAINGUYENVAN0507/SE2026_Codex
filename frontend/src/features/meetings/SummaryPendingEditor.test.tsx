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
import summary from '../../../../contracts/fixtures/api/summary_ready.json'
import { RemoteSummary } from './RemoteSummary'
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
it('A04: text typed while a summary save is pending should remain available', async () => {
  const wait = deferred()
  let received = false
  server.use(
    http.put('*/api/v1/meetings/:id/summary', async () => {
      received = true
      await wait.promise
      return HttpResponse.json({
        ...summary,
        content: { ...summary.content, overview: 'Bản đang gửi' },
        version: 3,
      })
    }),
  )
  mount(<RemoteSummary meeting={meeting} onSeek={() => {}} />)
  const u = userEvent.setup()
  await u.click(
    await screen.findByRole('button', { name: 'Chỉnh sửa', exact: true }),
  )
  fireEvent.change(
    screen.getByRole('textbox', { name: 'Chỉnh sửa tổng quan' }),
    { target: { value: 'Bản đang gửi' } },
  )
  await u.click(screen.getByRole('button', { name: 'Lưu', exact: true }))
  await waitFor(() => expect(received).toBe(true))
  expect(
    screen.getByRole('textbox', { name: 'Chỉnh sửa tổng quan' }),
  ).toBeDisabled()
  expect(
    screen.getByRole('button', { name: 'Hủy', exact: true }),
  ).toBeDisabled()
  await act(async () => wait.resolve())
  await screen.findByText('Bản đang gửi')
  expect(
    screen.queryByRole('textbox', { name: 'Chỉnh sửa tổng quan' }),
  ).not.toBeInTheDocument()
})
