import messageFixture from '../../../../contracts/fixtures/api/conversation_messages.json'
import ownerMeeting from '../../../../contracts/fixtures/api/meeting_processing.json'
import userEvent from '@testing-library/user-event'
import {
  act,
  fireEvent,
  cleanup,
  screen,
  waitFor,
  within,
} from '@testing-library/react'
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

it('FE-22: Enter sends plain text and a failed message retries with the same client ID', async () => {
  const ids: string[] = [],
    handler = vi.fn(async ({ request }: { request: Request }) => {
      const body = await request.json()
      ids.push(body.client_message_id)
      if (ids.length === 1)
        return HttpResponse.json(
          { error: { code: 'INTERNAL_ERROR', message: 'PRIVATE_CHAT_CANARY' } },
          { status: 500 },
        )
      return HttpResponse.json(
        {
          id: 'sent-one',
          seq: 6,
          kind: 'text',
          sender: { id: 'me', display_name: 'Tôi' },
          body: body.body,
          meeting: null,
          created_at: '2026-12-24T03:00:00Z',
        },
        { status: 201 },
      )
    })
  server.use(http.post('*/api/v1/conversations/:id/messages', handler))
  mount()
  const u = userEvent.setup(),
    input = await screen.findByRole('textbox', { name: 'Nội dung tin nhắn' })
  await waitFor(() => expect(input).toBeEnabled())
  await u.type(input, '<script>alert(1)</script>')
  await u.keyboard('{Enter}')
  await screen.findByRole('button', { name: 'Gửi lại' })
  expect(input).toHaveValue('<script>alert(1)</script>')
  expect(screen.queryByText('PRIVATE_CHAT_CANARY')).not.toBeInTheDocument()
  await u.click(screen.getByRole('button', { name: 'Gửi lại' }))
  await waitFor(() => expect(input).toHaveValue(''))
  expect(ids).toHaveLength(2)
  expect(ids[0]).toBe(ids[1])
  expect(screen.getAllByText('<script>alert(1)</script>')).toHaveLength(1)
  expect(document.querySelector('.chat-scroll script')).toBeNull()
})
it('FE-22: composition and Shift+Enter do not send, and 2001 characters are blocked', async () => {
  const posted = vi.fn()
  server.use(
    http.post('*/api/v1/conversations/:id/messages', () => {
      posted()
      return new HttpResponse(null, { status: 500 })
    }),
  )
  mount()
  const input = await screen.findByRole('textbox', {
    name: 'Nội dung tin nhắn',
  })
  await waitFor(() => expect(input).toBeEnabled())
  fireEvent.change(input, { target: { value: 'Tiếng Việt' } })
  fireEvent.compositionStart(input)
  fireEvent.keyDown(input, { key: 'Enter' })
  fireEvent.compositionEnd(input)
  fireEvent.keyDown(input, { key: 'Enter', isComposing: true })
  fireEvent.keyDown(input, { key: 'Enter', shiftKey: true })
  expect(posted).not.toHaveBeenCalled()
  fireEvent.change(input, { target: { value: 'x'.repeat(2001) } })
  expect(screen.getByRole('button', { name: 'Gửi tin' })).toBeDisabled()
  expect(screen.getByText('Tin nhắn vượt quá 2000 ký tự.')).toBeInTheDocument()
})
it('FE-22: rate limit retains draft and retry is locked for Retry-After', async () => {
  server.use(
    http.post('*/api/v1/conversations/:id/messages', () =>
      HttpResponse.json(
        { error: { code: 'RATE_LIMITED', message: 'PRIVATE_CHAT_CANARY' } },
        { status: 429, headers: { 'Retry-After': '1' } },
      ),
    ),
  )
  mount()
  const u = userEvent.setup(),
    input = await screen.findByRole('textbox', { name: 'Nội dung tin nhắn' })
  await waitFor(() => expect(input).toBeEnabled())
  await u.type(input, 'Giữ bản này')
  await u.click(screen.getByRole('button', { name: 'Gửi tin' }))
  const retry = await screen.findByRole('button', { name: 'Gửi lại' })
  expect(input).toHaveValue('Giữ bản này')
  expect(retry).toBeDisabled()
  expect(screen.getByText(/Chờ 1 giây/)).toBeInTheDocument()
  await waitFor(() => expect(retry).toBeEnabled(), { timeout: 2500 })
})

it('FE-22: loading before the first sequence preserves the visible scroll anchor', async () => {
  const message = (seq: number) => ({
    id: 'message-' + seq,
    seq,
    kind: 'text',
    sender: { id: 'other', display_name: 'Người thử' },
    body: 'Tin ' + seq,
    meeting: null,
    created_at: '2026-12-24T03:00:00Z',
  })
  const cursors: string[] = []
  server.use(
    http.get('*/api/v1/conversations/:id/messages', ({ request }) => {
      const url = new URL(request.url),
        before = url.searchParams.get('before')
      if (before) cursors.push(before)
      return HttpResponse.json({
        items: Array.from({ length: 50 }, (_, i) =>
          message((before ? 51 : 101) + i),
        ),
      })
    }),
  )
  mount()
  await screen.findByText('Tin 101')
  const log = screen.getByRole('log')
  Object.defineProperty(log, 'scrollHeight', {
    configurable: true,
    get: () => within(log).queryAllByRole('listitem').length * 80,
  })
  Object.defineProperty(log, 'clientHeight', { configurable: true, value: 300 })
  log.scrollTop = 80
  fireEvent.scroll(log)
  await userEvent
    .setup()
    .click(screen.getByRole('button', { name: 'Tải tin cũ' }))
  await screen.findByText('Tin 51')
  expect(cursors).toEqual(['101'])
  expect(log.scrollTop).toBe(4080)
  expect(within(log).getAllByRole('listitem')).toHaveLength(100)
})
it('FE-22: new messages while reading older ones do not jump the scroll position', async () => {
  const view = mount()
  await screen.findByText(/Em gửi anh biên bản/)
  const log = screen.getByRole('log')
  Object.defineProperty(log, 'scrollHeight', {
    configurable: true,
    value: 1500,
  })
  Object.defineProperty(log, 'clientHeight', { configurable: true, value: 300 })
  log.scrollTop = 100
  fireEvent.scroll(log)
  await act(async () => {
    view.client.setQueryData(
      ['chat-messages', id],
      (current: { items: unknown[]; hasOlder: boolean }) => ({
        ...current,
        items: [
          ...current.items,
          {
            id: 'new-message',
            seq: 6,
            kind: 'text',
            sender: { id: 'other', display_name: 'Người thử' },
            body: 'Tin đến sau',
            meeting: null,
            created_at: '2026-12-24T03:00:00Z',
          },
        ],
      }),
    )
  })
  await screen.findByText('Tin đến sau')
  expect(log.scrollTop).toBe(100)
  await userEvent
    .setup()
    .click(screen.getByRole('button', { name: 'Có tin mới' }))
  expect(log.scrollTop).toBe(1500)
})

it('FE-22: an available card links to the meeting and its title disappears after revocation', async () => {
  const view = mount(),
    title = 'Rà soát nội dung tháng 12'
  await screen.findByRole('link', { name: new RegExp(title) })
  server.use(
    http.get('*/api/v1/conversations/:id/messages', ({ request }) => {
      const after = Number(new URL(request.url).searchParams.get('after') || 0)
      return HttpResponse.json({
        items:
          after >= 5
            ? []
            : messageFixture.items.map((m) =>
                m.kind === 'meeting'
                  ? {
                      ...m,
                      meeting: {
                        available: false,
                        id: null,
                        title: null,
                        meeting_date: null,
                        status: null,
                      },
                    }
                  : m,
              ),
      })
    }),
  )
  await act(async () => {
    await view.client.refetchQueries({ queryKey: ['chat-messages', id] })
  })
  expect(
    view.client
      .getQueryData<{ items: { meeting?: { available: boolean } }[] }>([
        'chat-messages',
        id,
      ])
      ?.items.at(-1)?.meeting?.available,
  ).toBe(false)
  await waitFor(() =>
    expect(
      screen.queryByRole('link', { name: new RegExp(title) }),
    ).not.toBeInTheDocument(),
  )
  expect(screen.queryByText(title)).not.toBeInTheDocument()
  expect(screen.getAllByText('Không còn được chia sẻ')).toHaveLength(2)
})
it('FE-22: sending a meeting warns about audio access and sends only its ID', async () => {
  const bodies: unknown[] = []
  server.use(
    http.post('*/api/v1/conversations/:id/messages', async ({ request }) => {
      const body = (await request.json()) as { meeting_id: string }
      bodies.push(body)
      return HttpResponse.json(
        {
          id: 'card-sent',
          seq: 6,
          kind: 'meeting',
          sender: { id: 'me', display_name: 'Tôi' },
          body: null,
          meeting: {
            available: true,
            id: body.meeting_id,
            title: 'Thẻ thử tổng hợp',
            meeting_date: '2026-12-24',
            status: 'ready',
          },
          created_at: '2026-12-24T03:00:00Z',
        },
        { status: 201 },
      )
    }),
  )
  const view = mount()
  view.client.setQueryDefaults(['shares'], { gcTime: Infinity })
  view.client.setQueryData(['shares', ownerMeeting.id], { items: [] })
  const u = userEvent.setup(),
    button = await screen.findByRole('button', { name: 'Đính kèm cuộc họp' })
  await waitFor(() => expect(button).toBeEnabled())
  await u.click(button)
  expect(
    screen.getByText(/Người nhận sẽ xem được biên bản và nghe được bản ghi/),
  ).toBeInTheDocument()
  const dialog = screen.getByRole('alertdialog')
  const radios = await within(dialog).findAllByRole('radio')
  await u.click(
    radios.find((r) => r.getAttribute('value') === ownerMeeting.id) ||
      radios[0],
  )
  await u.click(within(dialog).getByRole('button', { name: 'Gửi cuộc họp' }))
  await screen.findByRole('link', { name: /Thẻ thử tổng hợp/ })
  expect(bodies).toHaveLength(1)
  expect(bodies[0]).toMatchObject({
    meeting_id: expect.any(String),
    client_message_id: expect.any(String),
  })
  expect(bodies[0]).not.toHaveProperty('body')
  expect(
    view.client.getQueryState(['shares', ownerMeeting.id])?.isInvalidated,
  ).toBe(true)
})

it('FE-22: a pending send cannot restore private message cache after access is lost', async () => {
  let release!: (value: Response) => void
  const response = new Promise<Response>((resolve) => {
    release = resolve
  })
  server.use(http.post('*/api/v1/conversations/:id/messages', () => response))
  const view = mount()
  const u = userEvent.setup(),
    input = await screen.findByRole('textbox', { name: 'Nội dung tin nhắn' })
  await waitFor(() => expect(input).toBeEnabled())
  await u.type(input, 'Tin đang gửi tổng hợp')
  await u.click(screen.getByRole('button', { name: 'Gửi tin' }))
  await screen.findByText('Đang gửi', { exact: true })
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
  await act(async () => {
    release(
      HttpResponse.json(
        {
          id: 'late',
          seq: 6,
          kind: 'text',
          sender: { id: 'me', display_name: 'Tôi' },
          body: 'Tin đang gửi tổng hợp',
          meeting: null,
          created_at: '2026-12-24T03:00:00Z',
        },
        { status: 201 },
      ),
    )
    await Promise.resolve()
  })
  await waitFor(() =>
    expect(view.client.getQueryData(['chat-messages', id])).toBeUndefined(),
  )
  expect(screen.queryByText('Tin đang gửi tổng hợp')).not.toBeInTheDocument()
})

it('FE-22: a resized viewport follows the latest message but preserves an older reading position', async () => {
  let resized: (() => void) | undefined
  const disconnected = vi.fn()
  vi.stubGlobal(
    'ResizeObserver',
    class {
      constructor(callback: () => void) {
        resized = callback
      }
      observe() {}
      disconnect = disconnected
    },
  )
  try {
    const view = mount()
    const log = await screen.findByRole('log')
    await within(log).findByText(/Em gửi anh biên bản/)
    Object.defineProperties(log, {
      scrollHeight: { configurable: true, value: 1000 },
      clientHeight: { configurable: true, value: 300 },
    })
    expect(resized).toBeTypeOf('function')
    act(() => resized?.())
    expect(log.scrollTop).toBe(1000)
    log.scrollTop = 200
    fireEvent.scroll(log)
    act(() => resized?.())
    expect(log.scrollTop).toBe(200)
    view.unmount()
    expect(disconnected).toHaveBeenCalledOnce()
  } finally {
    vi.unstubAllGlobals()
  }
})
