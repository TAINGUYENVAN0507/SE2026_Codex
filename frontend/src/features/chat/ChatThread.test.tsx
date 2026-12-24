import { act, cleanup, screen, waitFor, within } from '@testing-library/react'
import { setupServer } from 'msw/node'
import { http, HttpResponse } from 'msw'
import { afterAll, afterEach, beforeAll, expect, it, vi } from 'vitest'
import { handlers, resetMockMeetings } from '../../mocks/handlers'
import { renderFeature } from '../../test/renderFeature'
import fixture from '../../../../contracts/fixtures/api/conversation_list.json'
const id = fixture.items[0].id,
  server = setupServer(...handlers),
  clients: ReturnType<typeof renderFeature>['client'][] = []
function mount() {
  const view = renderFeature('/messages/' + id)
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
  vi.restoreAllMocks()
})
it('FE-22: reads ordered messages including sequence gaps and renders HTML as text', async () => {
  mount()
  const log = await screen.findByRole('log')
  await within(log).findByText(/Em gửi anh biên bản/)
  expect(within(log).getAllByRole('listitem')).toHaveLength(4)
  expect(within(log).getByText('Không còn được chia sẻ')).toBeInTheDocument()
})
it('FE-22: conversation 404 clears cached text and removes the transcript from the screen', async () => {
  const view = mount()
  await screen.findByText(/Em gửi anh biên bản/)
  server.use(
    http.get('*/api/v1/conversations/:id/messages', () =>
      HttpResponse.json(
        {
          error: {
            code: 'CONVERSATION_NOT_FOUND',
            message: 'PRIVATE_CHAT_CANARY',
          },
        },
        { status: 404 },
      ),
    ),
  )
  await act(async () => {
    await view.client.refetchQueries({ queryKey: ['chat-messages', id] })
  })
  await screen.findByRole('heading', { name: 'Không tìm thấy hội thoại' })
  expect(screen.queryByText(/Em gửi anh biên bản/)).not.toBeInTheDocument()
  await waitFor(() =>
    expect(view.client.getQueryData(['chat-messages', id])).toBeUndefined(),
  )
  expect(screen.queryByText('PRIVATE_CHAT_CANARY')).not.toBeInTheDocument()
})
