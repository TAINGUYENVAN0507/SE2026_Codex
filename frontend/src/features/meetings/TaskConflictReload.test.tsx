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

// C, review #101 ngày 2026-12-07. Công việc vẫn còn (cùng id) nhưng đã được sửa ở nơi khác
// lên version 2. Lưu bản nháp → 409; bấm "Tải lại danh sách công việc" → bản nháp vẫn còn,
// nhưng lần Lưu sau vẫn gửi version 1 nên lại nhận 409. Không có đường nào lưu bản nháp sau
// khi đã xem bản mới, ngoài việc hủy bản nháp rồi gõ lại. Tóm tắt đã có nút "Tiếp tục với bản
// nháp" (#101 việc 4); công việc cần một đường tương tự. Test này chấp nhận cả hai cách sửa:
// có nút xác nhận tiếp tục với bản nháp, hoặc lần lưu sau khi tải lại dùng version mới.
// `it.fails`: đang đỏ đúng như mô tả. Khi A sửa xong, test báo lỗi; bỏ `.fails`.
it.fails(
  'FE-12/16: after a 409 and a reload, the draft of a task still on the list can be saved',
  async () => {
    const old = { ...itemFixture.items[0], version: 1 }
    let current = old
    const patches: { version: number; description?: string }[] = []
    server.use(
      http.get('*/api/v1/meetings/:id/action-items', () =>
        HttpResponse.json({ ...itemFixture, items: [current] }),
      ),
      http.patch(
        '*/api/v1/meetings/:id/action-items/:item',
        async ({ request }) => {
          const body = (await request.json()) as {
            version: number
            description?: string
          }
          patches.push(body)
          if (body.version !== current.version)
            return HttpResponse.json(
              {
                error: {
                  code: 'VERSION_CONFLICT',
                  message: 'Xung đột',
                  details: { current },
                },
              },
              { status: 409 },
            )
          current = { ...current, ...body, version: current.version + 1 }
          return HttpResponse.json(current)
        },
      ),
    )
    renderTasks()
    await screen.findByText(old.description)
    current = { ...old, description: 'Sửa ở tab khác', version: 2 }
    const user = userEvent.setup()
    await user.click(
      screen.getByRole('button', { name: `Sửa công việc ${old.id}` }),
    )
    fireEvent.change(screen.getByRole('textbox', { name: 'Sửa nội dung' }), {
      target: { value: 'Nháp của tôi' },
    })
    await user.click(screen.getByRole('button', { name: 'Lưu công việc' }))
    const dialog = within(await screen.findByRole('alertdialog'))
    await user.click(
      dialog.getByRole('button', { name: 'Tải lại danh sách công việc' }),
    )
    await waitFor(() =>
      expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument(),
    )
    expect(screen.getByRole('textbox', { name: 'Sửa nội dung' })).toHaveValue(
      'Nháp của tôi',
    )
    const keep = screen.queryByRole('button', { name: /Tiếp tục với bản nháp/ })
    if (keep) await user.click(keep)
    await user.click(screen.getByRole('button', { name: 'Lưu công việc' }))
    await waitFor(() => expect(patches).toHaveLength(2))
    expect(patches[1]).toEqual(
      expect.objectContaining({ version: 2, description: 'Nháp của tôi' }),
    )
    await waitFor(() =>
      expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument(),
    )
    expect(current).toEqual(
      expect.objectContaining({ version: 3, description: 'Nháp của tôi' }),
    )
  },
)
