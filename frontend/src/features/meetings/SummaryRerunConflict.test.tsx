import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  act,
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
import ready from '../../../../contracts/fixtures/api/summary_ready.json'
import { type MeetingDetail, type TranscriptData } from '../../api/client'
import { handlers, resetMockMeetings } from '../../mocks/handlers'
import { apiMeetingToView } from './apiModel'
import { RemoteSummary } from './RemoteSummary'

const server = setupServer(...handlers)
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(() => {
  server.resetHandlers()
  cleanup()
  resetMockMeetings()
})
afterAll(() => server.close())

function renderSummary(onSeek = vi.fn()) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  const meeting = apiMeetingToView(
    meetingFixture as MeetingDetail,
    transcriptFixture as TranscriptData,
  )
  render(
    <QueryClientProvider client={client}>
      <RemoteSummary meeting={meeting} onSeek={onSeek} />
    </QueryClientProvider>,
  )
  return client
}

it('FE-12/16: a newer AI summary refuses the old version without losing the draft', async () => {
  const current = {
    ...ready,
    version: 2,
    content: { ...ready.content, overview: 'Tổng quan AI mới sau chạy lại' },
  }
  let changed = false,
    reads = 0
  const bodies: unknown[] = []
  server.use(
    http.get('*/api/v1/meetings/:id/summary', () => {
      reads++
      return HttpResponse.json(changed ? current : { ...ready, version: 1 })
    }),
    http.put('*/api/v1/meetings/:id/summary', async ({ request }) => {
      const payload = (await request.json()) as {
        version: number
        content: typeof ready.content
      }
      bodies.push(payload)
      if (payload.version === 2)
        return HttpResponse.json({
          ...current,
          version: 3,
          content: payload.content,
          is_edited: true,
        })
      return HttpResponse.json(
        {
          error: {
            code: 'VERSION_CONFLICT',
            message: 'CANARY_PRIVATE',
            details: { current },
          },
        },
        { status: 409 },
      )
    }),
  )
  renderSummary()
  await screen.findByText(ready.content.overview)
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: 'Chỉnh sửa' }))
  const field = screen.getByRole('textbox', { name: 'Chỉnh sửa tổng quan' })
  fireEvent.change(field, { target: { value: 'Bản nháp của tôi cần giữ' } })
  changed = true
  await user.click(screen.getByRole('button', { name: 'Lưu' }))
  const dialog = await screen.findByRole('alertdialog')
  expect(field).toHaveValue('Bản nháp của tôi cần giữ')
  expect(bodies).toEqual([expect.objectContaining({ version: 1 })])
  expect(screen.queryByText(/CANARY_PRIVATE/)).not.toBeInTheDocument()
  await user.click(within(dialog).getByRole('button', { name: 'Xem bản mới' }))
  expect(
    await within(dialog).findByText(current.content.overview),
  ).toBeVisible()
  expect(field).toHaveValue('Bản nháp của tôi cần giữ')
  expect(reads).toBe(2)
  expect(bodies).toHaveLength(1)
  await user.click(within(dialog).getByRole('button', { name: 'Để sau' }))
  expect(field).toHaveValue('Bản nháp của tôi cần giữ')
  expect(field).not.toBeDisabled()
  await user.click(screen.getByRole('button', { name: 'Lưu' }))
  const next = await screen.findByRole('alertdialog')
  expect(bodies).toEqual([
    expect.objectContaining({ version: 1 }),
    expect.objectContaining({ version: 1 }),
  ])
  await user.click(within(next).getByRole('button', { name: 'Xem bản mới' }))
  await within(next).findByText(current.content.overview)
  await user.click(
    within(next).getByRole('button', { name: 'Tiếp tục với bản nháp' }),
  )
  expect(bodies).toHaveLength(2)
  await user.click(screen.getByRole('button', { name: 'Lưu' }))
  expect(await screen.findByText('Bản nháp của tôi cần giữ')).toBeVisible()
  expect(bodies).toEqual([
    expect.objectContaining({ version: 1 }),
    expect.objectContaining({ version: 1 }),
    expect.objectContaining({ version: 2 }),
  ])
})

it('FE-12/16: a failed read of the newer summary keeps the draft for another attempt', async () => {
  let broken = false
  server.use(
    http.get('*/api/v1/meetings/:id/summary', () =>
      broken
        ? HttpResponse.json(
            {
              error: { code: 'SERVICE_UNAVAILABLE', message: 'CANARY_PRIVATE' },
            },
            { status: 503 },
          )
        : HttpResponse.json(ready),
    ),
    http.put('*/api/v1/meetings/:id/summary', () =>
      HttpResponse.json(
        { error: { code: 'VERSION_CONFLICT', message: 'CANARY_PRIVATE' } },
        { status: 409 },
      ),
    ),
  )
  renderSummary()
  await screen.findByText(ready.content.overview)
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: 'Chỉnh sửa' }))
  const field = screen.getByRole('textbox', { name: 'Chỉnh sửa tổng quan' })
  fireEvent.change(field, {
    target: { value: 'Nháp khi đọc bản mới thất bại' },
  })
  await user.click(screen.getByRole('button', { name: 'Lưu' }))
  const dialog = await screen.findByRole('alertdialog')
  broken = true
  await user.click(within(dialog).getByRole('button', { name: 'Xem bản mới' }))
  expect(await within(dialog).findByRole('alert')).toHaveTextContent(
    'Bản nháp vẫn được giữ',
  )
  expect(field).toHaveValue('Nháp khi đọc bản mới thất bại')
  expect(
    within(dialog).queryByRole('button', { name: 'Tiếp tục với bản nháp' }),
  ).not.toBeInTheDocument()
  broken = false
  await user.click(within(dialog).getByRole('button', { name: 'Xem bản mới' }))
  await within(dialog).findByText(ready.content.overview)
  await user.click(
    within(dialog).getByRole('button', { name: 'Tiếp tục với bản nháp' }),
  )
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
  expect(field).toHaveValue('Nháp khi đọc bản mới thất bại')
})

it('FE-12/16: a background refresh cannot silently advance a draft version', async () => {
  const bodies: { version: number }[] = []
  server.use(
    http.put('*/api/v1/meetings/:id/summary', async ({ request }) => {
      bodies.push((await request.json()) as { version: number })
      return HttpResponse.json(
        { error: { code: 'VERSION_CONFLICT', message: 'CANARY_PRIVATE' } },
        { status: 409 },
      )
    }),
  )
  const client = renderSummary()
  await screen.findByText(ready.content.overview)
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: 'Chỉnh sửa' }))
  const field = screen.getByRole('textbox', { name: 'Chỉnh sửa tổng quan' })
  fireEvent.change(field, { target: { value: 'Nháp giữ version lúc mở' } })
  await act(async () => {
    client.setQueryData(['summary', meetingFixture.id], {
      ...ready,
      version: ready.version + 1,
    })
  })
  await user.click(screen.getByRole('button', { name: 'Lưu' }))
  await screen.findByRole('alertdialog')
  expect(bodies).toEqual([expect.objectContaining({ version: ready.version })])
  expect(field).toHaveValue('Nháp giữ version lúc mở')
})
