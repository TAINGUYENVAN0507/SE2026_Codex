import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, expect, it, vi } from 'vitest'
import type { MeetingDetail, TranscriptData } from '../../api/client'
import { RemoteSummary } from './RemoteSummary'
import { apiMeetingToView } from './apiModel'
import meeting from '../../../../contracts/fixtures/api/meeting_processing.json'
import transcript from '../../../../contracts/fixtures/api/transcript_ready.json'
import summary from '../../../../contracts/fixtures/api/summary_ready.json'
import job from '../../../../contracts/fixtures/api/job_retry_scheduled.json'

const server = setupServer()
const clients: QueryClient[] = []
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(async () => {
  cleanup()
  for (const client of clients.splice(0)) {
    await client.cancelQueries()
    client.clear()
  }
  server.resetHandlers()
  vi.useRealTimers()
})
afterAll(() => server.close())
async function advance(ms = 100) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms)
  })
}

it.each(['missing', 'busy', 'network'] as const)(
  'FE-12/20: job read %s releases a permanent error but retries a transient one',
  async (kind) => {
    vi.useFakeTimers()
    let posts = 0,
      reads = 0,
      summaryReads = 0
    let finished = false
    server.use(
      http.get('*/api/v1/meetings/:id/summary', () => {
        summaryReads++
        return HttpResponse.json(
          finished ? summary : { ...summary, status: 'failed', content: null },
        )
      }),
      http.post('*/api/v1/meetings/:id/jobs', () => {
        posts++
        return HttpResponse.json({ ...job, status: 'queued' }, { status: 202 })
      }),
      http.get('*/api/v1/jobs/:id', () => {
        reads++
        if (kind === 'missing')
          return HttpResponse.json(
            { error: { code: 'NOT_FOUND', message: 'CANARY_PRIVATE' } },
            { status: 404 },
          )
        if (reads === 1)
          return kind === 'network'
            ? HttpResponse.error()
            : HttpResponse.json(
                {
                  error: {
                    code: 'SERVICE_UNAVAILABLE',
                    message: 'CANARY_PRIVATE',
                  },
                },
                { status: 503, headers: { 'Retry-After': '1' } },
              )
        finished = true
        return HttpResponse.json({ ...job, status: 'succeeded' })
      }),
    )
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false, gcTime: Infinity } },
    })
    clients.push(client)
    render(
      <QueryClientProvider client={client}>
        <RemoteSummary
          meeting={apiMeetingToView(
            { ...meeting, status: 'partial' } as MeetingDetail,
            transcript as TranscriptData,
          )}
          onSeek={() => {}}
        />
      </QueryClientProvider>,
    )
    await advance()
    fireEvent.click(screen.getByRole('button', { name: 'Tạo lại tóm tắt' }))
    await advance()
    if (kind === 'missing') {
      await advance()
      expect(
        screen.queryByLabelText('Đang tạo tóm tắt…'),
      ).not.toBeInTheDocument()
      expect(screen.getByRole('alert')).toHaveTextContent(
        'Không thể tiếp tục theo dõi lượt xử lý này',
      )
      expect(screen.getByRole('alert')).not.toHaveTextContent('CANARY')
      expect(
        screen.getByRole('button', { name: 'Tạo lại tóm tắt' }),
      ).toBeEnabled()
      expect(summaryReads).toBe(2)
    } else {
      expect(screen.getByLabelText('Đang tạo tóm tắt…')).toBeVisible()
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
      expect(
        screen.queryByText(/Chưa đọc được tiến độ/),
      ).not.toBeInTheDocument()
      expect(reads).toBe(1)
      await advance(kind === 'network' ? 4000 : 1000)
      await advance()
      expect(screen.getByText(summary.content.overview)).toBeVisible()
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    }
    const before = reads
    await advance(10000)
    expect(reads).toBe(before)
    expect(posts).toBe(1)
  },
)
