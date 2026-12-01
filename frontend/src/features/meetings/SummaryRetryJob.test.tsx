import { StrictMode } from 'react'
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, expect, it, vi } from 'vitest'
import {
  getMeeting,
  type MeetingDetail,
  type TranscriptData,
} from '../../api/client'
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
function MeetingObserver() {
  useQuery({
    queryKey: ['meeting', meeting.id],
    queryFn: () => getMeeting(meeting.id),
  })
  return null
}
it.each(['succeeded', 'failed'] as const)(
  'FE-12: retry follows its own job to %s even while summary still reports failed',
  async (terminal) => {
    vi.useFakeTimers()
    let state:
      'queued' | 'running' | 'retry_scheduled' | 'succeeded' | 'failed' =
      'queued'
    let posts = 0,
      summaryReads = 0,
      meetingReads = 0,
      jobReads = 0
    server.use(
      http.get('*/api/v1/meetings/:id/summary', () => {
        summaryReads++
        return HttpResponse.json(
          state === 'succeeded'
            ? summary
            : { ...summary, status: 'failed', content: null },
        )
      }),
      http.get('*/api/v1/meetings/:id', () => {
        meetingReads++
        return HttpResponse.json(meeting)
      }),
      http.post('*/api/v1/meetings/:id/jobs', async ({ request }) => {
        expect(await request.json()).toEqual({ from_stage: 'summarize' })
        posts++
        return HttpResponse.json(
          { ...job, status: 'queued', next_run_at: null },
          { status: 202 },
        )
      }),
      http.get('*/api/v1/jobs/:id', ({ params }) => {
        expect(params.id).toBe(job.id)
        jobReads++
        return HttpResponse.json({ ...job, status: state, next_run_at: null })
      }),
    )
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false, gcTime: Infinity } },
    })
    clients.push(client)
    render(
      <StrictMode>
        <QueryClientProvider client={client}>
          <MeetingObserver />
          <RemoteSummary
            meeting={apiMeetingToView(
              { ...meeting, status: 'partial' } as MeetingDetail,
              transcript as TranscriptData,
            )}
            onSeek={() => {}}
          />
        </QueryClientProvider>
      </StrictMode>,
    )
    await advance()
    fireEvent.click(screen.getByRole('button', { name: 'Tạo lại tóm tắt' }))
    await advance()
    for (const active of ['queued', 'running', 'retry_scheduled'] as const) {
      state = active
      await advance(2000)
      expect(
        screen.queryByRole('button', { name: 'Tạo lại tóm tắt' }),
      ).not.toBeInTheDocument()
      expect(screen.getByLabelText('Đang tạo tóm tắt…')).toBeVisible()
      expect(posts).toBe(1)
    }
    expect(summaryReads).toBe(1)
    const beforeMeetingReads = meetingReads
    state = terminal
    await advance(2000)
    await advance()
    if (terminal === 'succeeded')
      expect(screen.getByText(summary.content.overview)).toBeVisible()
    else {
      expect(
        screen.getByRole('button', { name: 'Tạo lại tóm tắt' }),
      ).toBeEnabled()
      expect(screen.getByText('Tạo tóm tắt thất bại.')).toBeVisible()
    }
    expect(summaryReads).toBe(2)
    expect(meetingReads).toBe(beforeMeetingReads + 1)
    const finishedJobReads = jobReads
    await advance(10_000)
    expect(jobReads).toBe(finishedJobReads)
    expect(summaryReads).toBe(2)
    expect(posts).toBe(1)
  },
)
