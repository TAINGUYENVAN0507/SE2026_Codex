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
import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import type { MeetingDetail, TranscriptData } from '../../api/client'
import { handlers, resetMockMeetings } from '../../mocks/handlers'
import meetingFixture from '../../../../contracts/fixtures/api/meeting_processing.json'
import transcriptFixture from '../../../../contracts/fixtures/api/transcript_ready.json'
import itemFixture from '../../../../contracts/fixtures/api/action_items.json'
import { apiMeetingToView } from './apiModel'
import { RemoteTasks } from './RemoteTasks'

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
function mount() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  })
  clients.push(client)
  render(
    <QueryClientProvider client={client}>
      <RemoteTasks
        meeting={apiMeetingToView(
          meetingFixture as MeetingDetail,
          transcriptFixture as TranscriptData,
        )}
        onSeek={() => {}}
      />
    </QueryClientProvider>,
  )
}

for (const shape of ['full', 'minimal'] as const) {
  it.each(['unchanged', 'manual', 'cleared'] as const)(
    `FE-13/16: ${shape} current speaker assignment is shown and %s draft intent is kept`,
    async (intent) => {
      const old = {
        ...itemFixture.items[0],
        assignee_name: null,
        assignee_speaker_id:
          intent === 'cleared' ? transcriptFixture.speakers[0].id : null,
        version: 1,
      }
      let current = {
        ...old,
        description: 'Nội dung từ tab khác',
        assignee_speaker_id: transcriptFixture.speakers[1].id,
        version: 2,
      }
      let reads = 0
      const writes: Record<string, unknown>[] = []
      server.use(
        http.get('*/api/v1/meetings/:id/action-items', () =>
          HttpResponse.json({ items: [reads++ ? current : old] }),
        ),
        http.patch(
          '*/api/v1/meetings/:id/action-items/:item',
          async ({ request }) => {
            const body = (await request.json()) as Record<string, unknown>
            writes.push(body)
            if (body.version === 1)
              return HttpResponse.json(
                {
                  error: {
                    code: 'VERSION_CONFLICT',
                    message: 'CANARY_PRIVATE',
                    details: {
                      current:
                        shape === 'full'
                          ? current
                          : { id: current.id, version: 2 },
                    },
                  },
                },
                { status: 409 },
              )
            current = { ...current, ...body, version: 3 }
            return HttpResponse.json(current)
          },
        ),
      )
      mount()
      const user = userEvent.setup()
      await user.click(
        await screen.findByRole('button', { name: `Sửa công việc ${old.id}` }),
      )
      fireEvent.change(screen.getByRole('textbox', { name: 'Sửa nội dung' }), {
        target: { value: 'Nháp nội dung của tôi' },
      })
      if (intent === 'manual')
        fireEvent.change(
          screen.getByRole('textbox', { name: 'Sửa người phụ trách' }),
          { target: { value: 'Người phụ trách tôi chọn' } },
        )
      if (intent === 'cleared')
        await user.selectOptions(
          screen.getByRole('combobox', { name: 'Sửa người nói' }),
          '',
        )
      await user.click(screen.getByRole('button', { name: 'Lưu công việc' }))
      const dialog = await screen.findByRole('alertdialog')
      if (shape === 'minimal')
        await user.click(
          within(dialog).getByRole('button', {
            name: 'Tải lại danh sách công việc',
          }),
        )
      const comparison = await screen.findByRole('region', {
        name: 'Bản công việc hiện tại',
      })
      const currentFields = within(comparison)
        .getAllByRole('definition')
        .slice(0, 2)
      expect(currentFields[0]).toHaveTextContent('Anh Minh')
      expect(writes).toHaveLength(1)
      expect(screen.queryByText(/CANARY_PRIVATE/)).not.toBeInTheDocument()
      await user.click(
        within(comparison).getByRole('button', {
          name: 'Tiếp tục với bản nháp',
        }),
      )
      expect(writes).toHaveLength(1)
      expect(screen.getByRole('textbox', { name: 'Sửa nội dung' })).toHaveValue(
        'Nháp nội dung của tôi',
      )
      if (intent === 'unchanged')
        expect(
          screen.getByRole('combobox', { name: 'Sửa người nói' }),
        ).toHaveValue(transcriptFixture.speakers[1].id)
      await user.click(screen.getByRole('button', { name: 'Lưu công việc' }))
      await screen.findByText('Nháp nội dung của tôi')
      expect(writes).toHaveLength(2)
      expect(writes[1]).toMatchObject({
        version: 2,
        description: 'Nháp nội dung của tôi',
        assignee_speaker_id:
          intent === 'unchanged' ? transcriptFixture.speakers[1].id : null,
        assignee_name: intent === 'manual' ? 'Người phụ trách tôi chọn' : null,
      })
      if (intent === 'unchanged')
        expect(
          within(
            screen
              .getByText('Nháp nội dung của tôi')
              .closest('.task') as HTMLElement,
          ).getByText('Anh Minh'),
        ).toBeVisible()
    },
  )
}

it('FE-13/16: a speaker id with no loaded name is not shown as unassigned', async () => {
  server.use(
    http.get('*/api/v1/meetings/:id/action-items', () =>
      HttpResponse.json({
        items: [
          {
            ...itemFixture.items[0],
            assignee_name: null,
            assignee_speaker_id: 'speaker-not-in-current-transcript',
          },
        ],
      }),
    ),
  )
  mount()
  expect(
    await screen.findByText('Người nói đã được gán (chưa có tên)'),
  ).toBeVisible()
  expect(screen.queryByText('Chưa giao')).not.toBeInTheDocument()
})
