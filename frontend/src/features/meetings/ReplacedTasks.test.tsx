import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, expect, it, vi } from 'vitest'
import meetingFixture from '../../../../contracts/fixtures/api/meeting_processing.json'
import transcriptFixture from '../../../../contracts/fixtures/api/transcript_ready.json'
import itemFixture from '../../../../contracts/fixtures/api/action_items.json'
import { type MeetingDetail, type TranscriptData } from '../../api/client'
import { handlers, resetMockMeetings } from '../../mocks/handlers'
import { apiMeetingToView } from './apiModel'
import { RemoteTasks } from './RemoteTasks'

const server = setupServer(...handlers)
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(() => {
  cleanup()
  server.resetHandlers()
  resetMockMeetings()
  vi.restoreAllMocks()
})
afterAll(() => server.close())

function renderTasks(onSeek = vi.fn()) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  const meeting = apiMeetingToView(
    meetingFixture as MeetingDetail,
    transcriptFixture as TranscriptData,
  )
  render(
    <QueryClientProvider client={client}>
      <RemoteTasks meeting={meeting} onSeek={onSeek} />
    </QueryClientProvider>,
  )
  return onSeek
}

it.each([404, 409])(
  'FE-12/16: replaced task answered %i keeps the draft and reloads only tasks',
  async (status) => {
    const old = { ...itemFixture.items[0], version: 1 }
    const fresh = {
      ...old,
      id: '00000000-0000-4000-8000-000000000002',
      description: 'Công việc AI mới sau chạy lại',
    }
    let changed = false,
      reads = 0
    const patches: unknown[] = []
    server.use(
      http.get('*/api/v1/meetings/:id/action-items', () => {
        reads++
        return HttpResponse.json({
          ...itemFixture,
          items: [changed ? fresh : old],
        })
      }),
      http.patch(
        '*/api/v1/meetings/:id/action-items/:item',
        async ({ request }) => {
          patches.push(await request.json())
          changed = true
          return HttpResponse.json(
            {
              error: {
                code: status === 404 ? 'NOT_FOUND' : 'VERSION_CONFLICT',
                message: 'CANARY_PRIVATE',
                details:
                  status === 409 ? { current: { ...old, version: 2 } } : null,
              },
            },
            { status },
          )
        },
      ),
    )
    renderTasks()
    await screen.findByText(old.description)
    const user = userEvent.setup()
    await user.click(
      screen.getByRole('button', { name: `Sửa công việc ${old.id}` }),
    )
    fireEvent.change(screen.getByRole('textbox', { name: 'Sửa nội dung' }), {
      target: { value: 'Bản nháp công việc cần giữ' },
    })
    await user.click(screen.getByRole('button', { name: 'Lưu công việc' }))
    await waitFor(() => expect(patches).toHaveLength(1))
    expect(screen.getByRole('textbox', { name: 'Sửa nội dung' })).toHaveValue(
      'Bản nháp công việc cần giữ',
    )
    const scope =
      status === 409 ? within(await screen.findByRole('alertdialog')) : screen
    await user.click(
      await scope.findByRole('button', { name: 'Tải lại danh sách công việc' }),
    )
    expect(await screen.findByText(fresh.description)).toBeVisible()
    expect(
      screen.getByRole('textbox', { name: 'Bản nháp công việc cũ' }),
    ).toHaveValue('Bản nháp công việc cần giữ')
    expect(patches).toEqual([
      expect.objectContaining({
        version: 1,
        description: 'Bản nháp công việc cần giữ',
      }),
    ])
    expect(reads).toBe(2)
    expect(screen.queryByText(/CANARY_PRIVATE/)).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Đóng bản nháp cũ' }))
    expect(
      screen.queryByRole('textbox', { name: 'Bản nháp công việc cũ' }),
    ).not.toBeInTheDocument()
  },
)

it('FE-12/16: reloading tasks after a 404 fails safely and can be tried again', async () => {
  const old = itemFixture.items[0]
  let reloadFails = false
  server.use(
    http.get('*/api/v1/meetings/:id/action-items', () =>
      reloadFails
        ? HttpResponse.json(
            {
              error: { code: 'SERVICE_UNAVAILABLE', message: 'CANARY_PRIVATE' },
            },
            { status: 503 },
          )
        : HttpResponse.json({ ...itemFixture, items: [old] }),
    ),
    http.patch('*/api/v1/meetings/:id/action-items/:item', () =>
      HttpResponse.json(
        { error: { code: 'NOT_FOUND', message: 'CANARY_PRIVATE' } },
        { status: 404 },
      ),
    ),
  )
  renderTasks()
  await screen.findByText(old.description)
  const user = userEvent.setup()
  await user.click(
    screen.getByRole('button', { name: `Sửa công việc ${old.id}` }),
  )
  const field = screen.getByRole('textbox', { name: 'Sửa nội dung' })
  fireEvent.change(field, { target: { value: 'Nháp giữ khi mạng lỗi' } })
  await user.click(screen.getByRole('button', { name: 'Lưu công việc' }))
  reloadFails = true
  await user.click(
    await screen.findByRole('button', { name: 'Tải lại danh sách công việc' }),
  )
  expect(
    await screen.findByText(
      'Không tải lại được công việc. Bản nháp vẫn được giữ; hãy thử lại.',
    ),
  ).toBeVisible()
  expect(field).toHaveValue('Nháp giữ khi mạng lỗi')
  reloadFails = false
  await user.click(
    screen.getByRole('button', { name: 'Tải lại danh sách công việc' }),
  )
  await waitFor(() =>
    expect(
      screen.queryByText(
        'Không tải lại được công việc. Bản nháp vẫn được giữ; hãy thử lại.',
      ),
    ).not.toBeInTheDocument(),
  )
  expect(field).toHaveValue('Nháp giữ khi mạng lỗi')
})
