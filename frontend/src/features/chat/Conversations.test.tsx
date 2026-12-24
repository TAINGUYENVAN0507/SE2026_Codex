import { cleanup, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { setupServer } from 'msw/node'
import { http, HttpResponse } from 'msw'
import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import { handlers, resetMockMeetings } from '../../mocks/handlers'
import { renderFeature } from '../../test/renderFeature'
const server = setupServer(...handlers)
const clients: ReturnType<typeof renderFeature>['client'][] = []
function mount() {
  const view = renderFeature('/messages')
  clients.push(view.client)
  return view
}
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterAll(() => server.close())
afterEach(async () => {
  cleanup()
  for (const c of clients.splice(0)) {
    await c.cancelQueries()
    c.clear()
  }
  server.resetHandlers()
  resetMockMeetings()
})
it('FE-22: lists conversations using a meeting preview rather than its title', async () => {
  mount()
  expect(await screen.findByRole('link', { name: /Chị Lan/ })).toHaveAttribute(
    'href',
    expect.stringContaining('/messages/'),
  )
  expect(screen.getByText('Đã gửi một cuộc họp')).toBeInTheDocument()
  expect(
    screen.queryByText('Rà soát nội dung tháng 12'),
  ).not.toBeInTheDocument()
})
it('FE-22: an empty list explains how to start a conversation', async () => {
  server.use(
    http.get('*/api/v1/conversations', () => HttpResponse.json({ items: [] })),
  )
  mount()
  expect(
    await screen.findByRole('heading', { name: 'Chưa có hội thoại' }),
  ).toBeInTheDocument()
})
it('FE-22: a failed list localizes the message and can be retried', async () => {
  server.use(
    http.get('*/api/v1/conversations', () =>
      HttpResponse.json(
        { error: { code: 'INTERNAL_ERROR', message: 'PRIVATE_CHAT_CANARY' } },
        { status: 500 },
      ),
    ),
  )
  mount()
  await screen.findByRole('alert')
  expect(screen.queryByText('PRIVATE_CHAT_CANARY')).not.toBeInTheDocument()
  server.use(
    http.get('*/api/v1/conversations', () => HttpResponse.json({ items: [] })),
  )
  await userEvent.setup().click(screen.getByRole('button', { name: 'Thử lại' }))
  await screen.findByRole('heading', { name: 'Chưa có hội thoại' })
})
