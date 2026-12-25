import { cleanup, screen, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, expect, it, vi } from 'vitest'
import { handlers } from '../../mocks/handlers'
import { renderFeature } from '../../test/renderFeature'
import meeting from '../../../../contracts/fixtures/api/meeting_processing.json'
import transcript from '../../../../contracts/fixtures/api/transcript_ready.json'
import summary from '../../../../contracts/fixtures/api/summary_ready.json'

const server = setupServer(...handlers)
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(() => {
  cleanup()
  server.resetHandlers()
  vi.restoreAllMocks()
})
afterAll(() => server.close())

// Lần chạy đầu: transcript ghi xong ở bước ghép, tóm tắt còn vài giây nữa.
function setup(status: 'processing' | 'ready') {
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
  server.use(
    http.get('*/api/v1/meetings/:id', () =>
      HttpResponse.json({ ...meeting, status, latest_job: null }),
    ),
    http.get('*/api/v1/meetings/:id/transcript', () =>
      HttpResponse.json(transcript),
    ),
    http.get('*/api/v1/meetings/:id/summary', () =>
      HttpResponse.json(
        status === 'ready'
          ? summary
          : { ...summary, status: 'pending', content: null },
      ),
    ),
  )
  renderFeature(`/meetings/${meeting.id}`)
}

it('FE-05: shows the transcript before the summary, but exports only the finished minutes', async () => {
  setup('processing')
  expect(await screen.findByText(transcript.segments[0].text)).toBeVisible()
  expect(screen.getByText('Đang xử lý')).toBeVisible()
  // API từ chối xuất tới khi tóm tắt xong (409 TRANSCRIPT_NOT_READY).
  const button = screen.getByRole('button', { name: 'Xuất biên bản' })
  await waitFor(() =>
    expect(button).toHaveAttribute('title', 'Chờ xử lý xong mới xuất được.'),
  )
  expect(button).toBeDisabled()
})

it('FE-05: a finished meeting can be exported', async () => {
  setup('ready')
  expect(await screen.findByText('Đã xử lý')).toBeVisible()
  await waitFor(() =>
    expect(screen.getByRole('button', { name: 'Xuất biên bản' })).toBeEnabled(),
  )
})
