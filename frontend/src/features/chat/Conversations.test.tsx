import { cleanup, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { setupServer } from 'msw/node'
import { http, HttpResponse } from 'msw'
import { afterAll, afterEach, beforeAll, expect, it, vi } from 'vitest'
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
  vi.restoreAllMocks()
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

it('FE-22: an unknown email stays in the form and closing restores focus', async () => {
  mount()
  const u = userEvent.setup()
  await u.click(screen.getByRole('button', { name: 'Tin nhắn mới' }))
  const input = screen.getByRole('textbox', { name: 'Email người nhận' })
  await u.type(input, 'missing@example.com')
  await u.click(screen.getByRole('button', { name: 'Mở hội thoại' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'Không tìm thấy người dùng',
  )
  expect(input).toHaveValue('missing@example.com')
  await u.click(screen.getByRole('button', { name: 'Hủy' }))
  expect(screen.getByRole('button', { name: 'Tin nhắn mới' })).toHaveFocus()
})
it('FE-22: an existing conversation opens on a 200 response', async () => {
  mount()
  const u = userEvent.setup()
  await u.click(screen.getByRole('button', { name: 'Tin nhắn mới' }))
  await u.type(
    screen.getByRole('textbox', { name: 'Email người nhận' }),
    'lan@example.com',
  )
  await u.click(screen.getByRole('button', { name: 'Mở hội thoại' }))
  await screen.findByRole('heading', { name: 'Chị Lan' })
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
})
it('FE-22: a group member can open its conversation from the group page', async () => {
  const view = renderFeature('/groups/6a1f0b20-52c3-4a7d-8b1e-2f3a4b5c6d01')
  clients.push(view.client)
  await userEvent
    .setup()
    .click(await screen.findByRole('button', { name: 'Mở hội thoại nhóm' }))
  await screen.findByRole('textbox', { name: 'Nội dung tin nhắn' })
  expect(
    await screen.findByRole('heading', { name: 'Nhóm sản phẩm' }),
  ).toBeInTheDocument()
})

it('FE-22: starting a direct chat from Share retains the selected meeting', async () => {
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
  const view = renderFeature('/meetings/8f6c2a1e-b2c3-4d4e-8f9a-0b1c2d3e4f5a')
  clients.push(view.client)
  const u = userEvent.setup()
  await u.click(await screen.findByRole('button', { name: 'Chia sẻ' }))
  await u.click(screen.getByRole('link', { name: 'Gửi vào tin nhắn' }))
  await u.click(await screen.findByRole('button', { name: 'Tin nhắn mới' }))
  await u.type(
    screen.getByRole('textbox', { name: 'Email người nhận' }),
    'lan@example.com',
  )
  await u.click(screen.getByRole('button', { name: 'Mở hội thoại' }))
  await screen.findByRole('alertdialog', { name: 'Gửi cuộc họp' })
  const selected = await screen.findByRole('radio', {
    name: /Họp sprint planning tuần 42/,
  })
  expect(selected).toBeChecked()
})
