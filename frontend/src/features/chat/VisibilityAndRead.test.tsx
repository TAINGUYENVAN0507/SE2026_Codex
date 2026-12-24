import {
  act,
  cleanup,
  fireEvent,
  screen,
  waitFor,
} from '@testing-library/react'
import { setupServer } from 'msw/node'
import { http, HttpResponse } from 'msw'
import { afterAll, afterEach, beforeAll, expect, it, vi } from 'vitest'
import { handlers, resetMockMeetings } from '../../mocks/handlers'
import { renderFeature } from '../../test/renderFeature'
import conversations from '../../../../contracts/fixtures/api/conversation_list.json'
import messages from '../../../../contracts/fixtures/api/conversation_messages.json'
const id = conversations.items[0].id,
  server = setupServer(...handlers),
  clients: ReturnType<typeof renderFeature>['client'][] = []
function mount(path = '/messages/' + id) {
  const view = renderFeature(path)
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
  vi.useRealTimers()
})
it('FE-22: unread badges cap at 99+ but expose the actual accessible count', async () => {
  server.use(
    http.get('*/api/v1/conversations', () =>
      HttpResponse.json({
        items: [{ ...conversations.items[0], unread_count: 123 }],
      }),
    ),
  )
  mount('/messages')
  await screen.findAllByText('123 tin chưa đọc')
  expect(screen.getAllByText('99+')).toHaveLength(2)
})
it('FE-22: hidden tabs never mark read; showing the last visible message marks its real seq', async () => {
  const state = vi
      .spyOn(document, 'visibilityState', 'get')
      .mockReturnValue('hidden'),
    read: number[] = []
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({
    top: 0,
    left: 0,
    right: 600,
    bottom: 500,
    width: 600,
    height: 500,
    x: 0,
    y: 0,
    toJSON: () => ({}),
  })
  server.use(
    http.put('*/api/v1/conversations/:id/read', async ({ request }) => {
      read.push(((await request.json()) as { seq: number }).seq)
      return new HttpResponse(null, { status: 204 })
    }),
  )
  mount()
  await screen.findByText(/Em gửi anh biên bản/)
  expect(read).toEqual([])
  state.mockReturnValue('visible')
  fireEvent(document, new Event('visibilitychange'))
  await waitFor(() => expect(read).toEqual([5]))
})
it('FE-22: the last message outside the visible region is not marked read', async () => {
  const read = vi.fn()
  server.use(
    http.put('*/api/v1/conversations/:id/read', () => {
      read()
      return new HttpResponse(null, { status: 204 })
    }),
  )
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(
    function (this: HTMLElement) {
      const top = this.hasAttribute('data-message-id') ? 1200 : 0
      return {
        top,
        left: 0,
        right: 500,
        bottom: top + 500,
        width: 500,
        height: 500,
        x: 0,
        y: top,
        toJSON: () => ({}),
      }
    },
  )
  mount()
  await screen.findByText(/Em gửi anh biên bản/)
  expect(read).not.toHaveBeenCalled()
})
it('FE-22: message and list polling stop while the page is hidden and resume when shown', async () => {
  vi.useFakeTimers()
  let count = 0
  const state = vi
    .spyOn(document, 'visibilityState', 'get')
    .mockReturnValue('visible')
  server.use(
    http.get('*/api/v1/conversations/:id/messages', () => {
      count++
      return HttpResponse.json(messages)
    }),
  )
  mount()
  await act(async () => {
    await vi.waitFor(() => expect(count).toBeGreaterThan(0))
  })
  await act(async () => {
    await vi.advanceTimersByTimeAsync(3000)
  })
  await act(async () => {
    await vi.waitFor(() => expect(count).toBeGreaterThan(1))
  })
  state.mockReturnValue('hidden')
  fireEvent(document, new Event('visibilitychange'))
  await act(async () => {
    await vi.advanceTimersByTimeAsync(100)
  })
  const before = count
  await act(async () => {
    await vi.advanceTimersByTimeAsync(30000)
  })
  expect(count).toBe(before)
  state.mockReturnValue('visible')
  fireEvent(document, new Event('visibilitychange'))
  await act(async () => {
    await vi.advanceTimersByTimeAsync(3000)
  })
  await act(async () => {
    await vi.waitFor(() => expect(count).toBeGreaterThan(before))
  })
})
