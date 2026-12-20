import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, act, waitFor } from '@testing-library/react'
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
import { ExportMenu } from '../export/ExportMenu'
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
it('A19: export options should follow the published server configuration', async () => {
  const v = mount(<ExportMenu meetingId={meeting.id} ready />)
  act(() =>
    v.client.setQueryData(['config'], { ...config, export_formats: ['txt'] }),
  )
  await userEvent.click(
    screen.getByRole('button', { name: 'Xuất biên bản', exact: true }),
  )
  expect(
    screen.queryByRole('button', { name: 'Dữ liệu (.json)', exact: true }),
  ).not.toBeInTheDocument()
})

it.each([{ formats: [] }, { formats: ['unknown'] }])(
  'does not offer unadvertised formats: %j',
  async ({ formats: export_formats }) => {
    const v = mount(<ExportMenu meetingId={meeting.id} ready />)
    act(() => v.client.setQueryData(['config'], { ...config, export_formats }))
    await waitFor(() =>
      expect(
        screen.getByRole('button', { name: 'Xuất biên bản' }),
      ).toBeDisabled(),
    )
    expect(screen.getByRole('status')).toHaveTextContent('Chưa có định dạng')
  },
)
it('waits for config, explains a failure and offers a safe retry', async () => {
  const response = deferred()
  let fail = true
  server.use(
    http.get('*/api/v1/config', async () => {
      await response.promise
      return fail
        ? HttpResponse.json(
            { error: { code: 'INTERNAL_ERROR', message: 'CANARY_PRIVATE' } },
            { status: 500 },
          )
        : HttpResponse.json({ ...config, export_formats: ['md'] })
    }),
  )
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  clients.push(client)
  render(
    <QueryClientProvider client={client}>
      <ExportMenu meetingId={meeting.id} ready />
    </QueryClientProvider>,
  )
  expect(screen.getByRole('button', { name: 'Xuất biên bản' })).toBeDisabled()
  expect(screen.getByRole('status')).toHaveTextContent('Đang tải định dạng')
  await act(async () => response.resolve())
  expect(await screen.findByRole('alert')).not.toHaveTextContent(
    'CANARY_PRIVATE',
  )
  fail = false
  await userEvent.click(
    screen.getByRole('button', { name: 'Tải lại cấu hình xuất' }),
  )
  await waitFor(() =>
    expect(screen.getByRole('button', { name: 'Xuất biên bản' })).toBeEnabled(),
  )
  await userEvent.click(screen.getByRole('button', { name: 'Xuất biên bản' }))
  expect(screen.getByRole('button', { name: 'Markdown (.md)' })).toBeVisible()
  expect(
    screen.queryByRole('button', { name: 'Văn bản (.txt)' }),
  ).not.toBeInTheDocument()
})
