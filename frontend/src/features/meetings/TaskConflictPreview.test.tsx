import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  cleanup,
  fireEvent,
  render,
  screen,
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

it.each(['full', 'minimal', 'missing'] as const)(
  'FE-12/16: conflict current %s is safe and offers a full comparison',
  async (shape) => {
    const old = { ...itemFixture.items[0], version: 1 }
    const current = {
      ...old,
      version: 2,
      description: 'Mô tả mới ở tab khác',
      assignee_name: 'Người phụ trách mới',
      due_date: '2026-12-15',
    }
    let reads = 0,
      patches = 0
    server.use(
      http.get('*/api/v1/meetings/:id/action-items', () =>
        HttpResponse.json({ ...itemFixture, items: [reads++ ? current : old] }),
      ),
      http.patch('*/api/v1/meetings/:id/action-items/:item', () => {
        patches++
        return HttpResponse.json(
          {
            error: {
              code: 'VERSION_CONFLICT',
              message: 'CANARY_PRIVATE',
              details:
                shape === 'missing'
                  ? null
                  : {
                      current:
                        shape === 'full'
                          ? current
                          : { id: current.id, version: current.version },
                    },
            },
          },
          { status: 409 },
        )
      }),
    )
    renderTasks()
    await screen.findByText(old.description)
    const user = userEvent.setup()
    await user.click(
      screen.getByRole('button', { name: `Sửa công việc ${old.id}` }),
    )
    fireEvent.change(screen.getByRole('textbox', { name: 'Sửa nội dung' }), {
      target: { value: 'Nội dung bản nháp của tôi' },
    })
    await user.click(screen.getByRole('button', { name: 'Lưu công việc' }))
    const dialog = await screen.findByRole('alertdialog')
    if (shape === 'full') {
      const comparison = within(dialog).getByRole('region', {
        name: 'Bản công việc hiện tại',
      })
      expect(within(comparison).getByText(current.description)).toBeVisible()
      expect(within(comparison).getByText(current.assignee_name)).toBeVisible()
      expect(within(comparison).getByText('15/12/2026')).toBeVisible()
      expect(
        within(comparison).getByText('Nội dung bản nháp của tôi'),
      ).toBeVisible()
      expect(reads).toBe(1)
    } else {
      expect(
        within(dialog).queryByRole('button', { name: 'Tiếp tục với bản nháp' }),
      ).not.toBeInTheDocument()
      await user.click(
        within(dialog).getByRole('button', {
          name: 'Tải lại danh sách công việc',
        }),
      )
      expect(await screen.findByText(current.description)).toBeVisible()
      expect(
        screen.getByRole('button', { name: 'Tiếp tục với bản nháp' }),
      ).toBeVisible()
      expect(reads).toBe(2)
    }
    expect(patches).toBe(1)
    expect(screen.queryByText(/CANARY_PRIVATE/)).not.toBeInTheDocument()
  },
)
