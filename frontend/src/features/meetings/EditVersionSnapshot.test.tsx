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
import { Transcript } from './Transcript'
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
it.each(['segment', 'speaker'] as const)(
  'A13-%s: an edit should keep its original version when server data refreshes',
  async (kind) => {
    let sent: Record<string, unknown> | null = null
    const id =
      kind === 'segment' ? meeting.segments[0].id : meeting.speakers[0].id
    server.use(
      http.patch(
        `*/api/v1/meetings/:id/${kind === 'segment' ? 'segments' : 'speakers'}/:entity`,
        async ({ request }) => {
          sent = (await request.json()) as Record<string, unknown>
          return HttpResponse.json(
            { error: { code: 'VERSION_CONFLICT', message: 'CANARY_PRIVATE' } },
            { status: 409 },
          )
        },
      ),
    )
    const view = mount(
      <Transcript
        meeting={meeting}
        transcriptReady
        position={0}
        onSeek={() => {}}
        onUpdate={() => {}}
      />,
    )
    const u = userEvent.setup()
    await u.click(
      screen.getByRole('button', {
        name:
          kind === 'segment'
            ? `Sửa đoạn ${id}`
            : `Đổi tên ${meeting.speakers[0].name}`,
      }),
    )
    fireEvent.change(
      screen.getByRole('textbox', {
        name:
          kind === 'segment'
            ? 'Chỉnh sửa transcript'
            : `Tên mới của ${meeting.speakers[0].name}`,
      }),
      { target: { value: 'Nội dung tôi sửa từ bản cũ' } },
    )
    const newer = {
      ...meeting,
      segments: meeting.segments.map((x) =>
        x.id === id
          ? {
              ...x,
              version: (x.version ?? 1) + 1,
              text: 'Bản mới của người khác',
            }
          : x,
      ),
      speakers: meeting.speakers.map((x) =>
        x.id === id ? { ...x, version: (x.version ?? 1) + 1 } : x,
      ),
    }
    view.rerender(
      <QueryClientProvider client={view.client}>
        <DemoStore>
          <MemoryRouter>
            <Transcript
              meeting={newer}
              transcriptReady
              position={0}
              onSeek={() => {}}
              onUpdate={() => {}}
            />
          </MemoryRouter>
        </DemoStore>
      </QueryClientProvider>,
    )
    await u.click(
      screen.getByRole('button', {
        name: kind === 'segment' ? 'Lưu thay đổi' : 'Lưu',
        exact: true,
      }),
    )
    await waitFor(() => expect(sent).not.toBeNull())
    expect(sent!.version).toBe(
      kind === 'segment'
        ? meeting.segments[0].version
        : meeting.speakers[0].version,
    )
  },
)
