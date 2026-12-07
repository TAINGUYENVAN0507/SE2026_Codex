import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import { RemoteSummary } from './RemoteSummary'
import { RemoteTasks } from './RemoteTasks'
import { apiMeetingToView } from './apiModel'
import type { MeetingDetail, TranscriptData } from '../../api/client'
import { handlers, resetMockMeetings } from '../../mocks/handlers'
import meetingFixture from '../../../../contracts/fixtures/api/meeting_processing.json'
import transcriptFixture from '../../../../contracts/fixtures/api/transcript_ready.json'
import itemFixture from '../../../../contracts/fixtures/api/action_items.json'

const server = setupServer(...handlers)
const clients: QueryClient[] = []
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(async () => {
  cleanup()
  for (const client of clients.splice(0)) {
    await client.cancelQueries()
    client.clear()
  }
  server.resetHandlers()
  resetMockMeetings()
})
afterAll(() => server.close())
function mount(kind: 'task' | 'summary') {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  })
  clients.push(client)
  const meeting = apiMeetingToView(
    meetingFixture as MeetingDetail,
    transcriptFixture as TranscriptData,
  )
  return render(
    <QueryClientProvider client={client}>
      {kind === 'task' ? (
        <RemoteTasks meeting={meeting} onSeek={() => {}} />
      ) : (
        <RemoteSummary meeting={meeting} onSeek={() => {}} />
      )}
    </QueryClientProvider>,
  )
}
async function open(kind: 'task' | 'summary') {
  await userEvent.click(
    await screen.findByRole('button', {
      name:
        kind === 'task'
          ? `Sửa công việc ${itemFixture.items[0].id}`
          : 'Chỉnh sửa',
    }),
  )
  return screen.getByRole('textbox', {
    name: kind === 'task' ? 'Sửa nội dung' : 'Chỉnh sửa tổng quan',
  })
}
function guarded() {
  const event = new Event('beforeunload', { cancelable: true })
  window.dispatchEvent(event)
  return event.defaultPrevented
}

it.each(['task', 'summary'] as const)(
  'FE-12: %s warns only after a change and removes the warning on cancel',
  async (kind) => {
    mount(kind)
    expect(guarded()).toBe(false)
    const field = await open(kind)
    expect(guarded()).toBe(false)
    fireEvent.change(field, { target: { value: 'Bản nháp tổng hợp chưa lưu' } })
    expect(guarded()).toBe(true)
    await userEvent.click(screen.getByRole('button', { name: 'Hủy' }))
    expect(guarded()).toBe(false)
  },
)
it.each(['task', 'summary'] as const)(
  'FE-12: %s successful save removes the leave warning',
  async (kind) => {
    mount(kind)
    const field = await open(kind)
    fireEvent.change(field, { target: { value: 'Bản nháp tổng hợp đã lưu' } })
    expect(guarded()).toBe(true)
    await userEvent.click(
      screen.getByRole('button', {
        name: kind === 'task' ? 'Lưu công việc' : 'Lưu',
      }),
    )
    await screen.findByText('Bản nháp tổng hợp đã lưu')
    expect(guarded()).toBe(false)
  },
)
it.each(['task', 'summary'] as const)(
  'FE-12: %s warns during 409, and a remount confirms the draft is in memory only',
  async (kind) => {
    const handler = () =>
      HttpResponse.json(
        { error: { code: 'VERSION_CONFLICT', message: 'CANARY_PRIVATE' } },
        { status: 409 },
      )
    server.use(
      kind === 'task'
        ? http.patch('*/api/v1/meetings/:id/action-items/:item', handler)
        : http.put('*/api/v1/meetings/:id/summary', handler),
    )
    const view = mount(kind)
    const field = await open(kind)
    fireEvent.change(field, {
      target: { value: 'Bản nháp mất nếu xác nhận rời trang' },
    })
    await userEvent.click(
      screen.getByRole('button', {
        name: kind === 'task' ? 'Lưu công việc' : 'Lưu',
      }),
    )
    await screen.findByRole('alertdialog')
    expect(guarded()).toBe(true)
    view.unmount()
    expect(guarded()).toBe(false)
    mount(kind)
    expect(await open(kind)).not.toHaveValue(
      'Bản nháp mất nếu xác nhận rời trang',
    )
    expect(guarded()).toBe(false)
  },
)
it('FE-12: an unsaved newly-created task also warns until saved', async () => {
  mount('task')
  const field = await screen.findByRole('textbox', { name: 'Thêm nội dung' })
  fireEvent.change(field, { target: { value: 'Công việc mới chưa lưu' } })
  expect(guarded()).toBe(true)
  await userEvent.click(screen.getByRole('button', { name: 'Thêm công việc' }))
  await screen.findByText('Công việc mới chưa lưu')
  expect(guarded()).toBe(false)
})
