import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, expect, it, vi } from 'vitest'
import App from '../App'
import { handlers, resetMockMeetings } from '../mocks/handlers'
import { resetMockAuth } from '../mocks/auth'
import user from '../../../contracts/fixtures/api/user_me.json'
import meeting from '../../../contracts/fixtures/api/meeting_processing.json'
import transcript from '../../../contracts/fixtures/api/transcript_ready.json'
import summary from '../../../contracts/fixtures/api/summary_ready.json'
import job from '../../../contracts/fixtures/api/job_retry_scheduled.json'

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
  resetMockAuth()
  resetMockMeetings()
  vi.restoreAllMocks()
  vi.useRealTimers()
})
afterAll(() => server.close())
async function advance(ms = 100) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms)
  })
}

it.each([true, false])(
  'FE-20: a ready page follows active rerun=%s and reads new results once',
  async (active) => {
    vi.useFakeTimers()
    vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
    let ended = false,
      meetingReads = 0,
      transcriptReads = 0,
      summaryReads = 0
    const currentJob = () => ({
      ...job,
      status: ended ? 'succeeded' : 'running',
      from_stage: 'asr',
      next_run_at: null,
    })
    const newText = 'Transcript mới sau khi xử lý lại'
    const newOverview = 'Tóm tắt mới sau khi xử lý lại'
    server.use(
      http.get('*/api/v1/meetings/:id', () => {
        meetingReads++
        return HttpResponse.json({
          ...meeting,
          status: 'ready',
          latest_job_id: active ? job.id : null,
          latest_job: active ? currentJob() : null,
        })
      }),
      http.get('*/api/v1/jobs/:id', () => HttpResponse.json(currentJob())),
      http.get('*/api/v1/meetings/:id/transcript', () => {
        transcriptReads++
        return HttpResponse.json(
          ended
            ? {
                ...transcript,
                segments: [
                  {
                    ...transcript.segments[0],
                    id: '11111111-2222-4333-8444-555555555555',
                    text: newText,
                    ai_text: newText,
                  },
                ],
              }
            : transcript,
        )
      }),
      http.get('*/api/v1/meetings/:id/summary', () => {
        summaryReads++
        return HttpResponse.json(
          ended
            ? {
                ...summary,
                content: { ...summary.content, overview: newOverview },
              }
            : summary,
        )
      }),
    )
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false, gcTime: Infinity } },
    })
    clients.push(client)
    client.setQueryData(['me'], user)
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={[`/meetings/${meeting.id}`]}>
          <App />
        </MemoryRouter>
      </QueryClientProvider>,
    )
    await advance()
    await advance()
    expect(screen.getByText(transcript.segments[0].text)).toBeVisible()
    expect(screen.getByText(summary.content.overview)).toBeVisible()
    const initialReads = meetingReads
    await advance(2100)
    if (active) {
      expect(meetingReads).toBeGreaterThan(initialReads)
      ended = true
      await advance(2100)
      await advance()
      await advance()
      expect(screen.getByText(newText)).toBeVisible()
      expect(screen.getByText(newOverview)).toBeVisible()
      expect(transcriptReads).toBe(2)
      expect(summaryReads).toBe(2)
    } else {
      expect(meetingReads).toBe(initialReads)
      expect(transcriptReads).toBe(1)
      expect(summaryReads).toBe(1)
    }
    const terminalReads = meetingReads
    await advance(10000)
    expect(meetingReads).toBe(terminalReads)
  },
)
