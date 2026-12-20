import { useState } from 'react'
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
function guarded() {
  const event = new Event('beforeunload', { cancelable: true })
  window.dispatchEvent(event)
  return event.defaultPrevented
}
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
it.each(['summary', 'tasks'] as const)(
  'A01-%s: switching detail tabs should preserve an unsaved draft',
  async (kind) => {
    mount(<Panel initial={kind} />)
    const u = userEvent.setup()
    await u.click(
      await screen.findByRole('button', {
        name:
          kind === 'tasks' ? `Sửa công việc ${tasks.items[0].id}` : 'Chỉnh sửa',
        exact: true,
      }),
    )
    const field = kind === 'tasks' ? 'Sửa nội dung' : 'Chỉnh sửa tổng quan'
    fireEvent.change(screen.getByRole('textbox', { name: field }), {
      target: { value: 'Bản nháp cần giữ qua đổi tab' },
    })
    expect(guarded()).toBe(true)
    await u.click(screen.getByRole('button', { name: 'Lịch sử', exact: true }))
    await screen.findByRole('region', { name: 'Lịch sử chỉnh sửa' })
    await u.click(
      screen.getByRole('button', {
        name: kind === 'tasks' ? 'Công việc' : 'Tóm tắt',
        exact: true,
      }),
    )

    expect(screen.getByRole('textbox', { name: field })).toHaveValue(
      'Bản nháp cần giữ qua đổi tab',
    )
  },
)
