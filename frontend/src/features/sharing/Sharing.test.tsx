import { cleanup, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { setupServer } from 'msw/node'
import { http, HttpResponse } from 'msw'
import {
  afterAll,
  afterEach,
  beforeAll,
  beforeEach,
  expect,
  it,
  vi,
} from 'vitest'
import { handlers, resetMockMeetings } from '../../mocks/handlers'
import { renderFeature } from '../../test/renderFeature'
import meeting from '../../../../contracts/fixtures/api/meeting_processing.json'
import group from '../../../../contracts/fixtures/api/group_detail.json'
const server = setupServer(...handlers)
const clients: ReturnType<typeof renderFeature>['client'][] = []
function mount(path = '/meetings/' + meeting.id) {
  const view = renderFeature(path)
  clients.push(view.client)
  return view
}
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterAll(() => server.close())
beforeEach(() => {
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
})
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
it('FE-21: shares to the same group once, revokes it and restores trigger focus', async () => {
  const u = userEvent.setup()
  mount()
  await u.click(await screen.findByRole('button', { name: 'Chia sẻ' }))
  expect(
    screen.getByText(/Người nhận xem được biên bản và nghe được bản ghi/),
  ).toBeInTheDocument()
  await u.selectOptions(
    await screen.findByRole('combobox', { name: 'Chọn nhóm' }),
    group.id,
  )
  await u.click(screen.getByRole('button', { name: 'Chia sẻ cuộc họp' }))
  await screen.findByText('Đã chia sẻ cuộc họp.')
  expect(
    screen.getAllByRole('button', { name: 'Thu hồi Nhóm sản phẩm' }),
  ).toHaveLength(1)
  await u.click(screen.getByRole('button', { name: 'Thu hồi Nhóm sản phẩm' }))
  await waitFor(() =>
    expect(
      screen.queryByRole('button', { name: 'Thu hồi Nhóm sản phẩm' }),
    ).not.toBeInTheDocument(),
  )
  await u.keyboard('{Escape}')
  expect(screen.getByRole('button', { name: 'Chia sẻ' })).toHaveFocus()
})
it('FE-21: an unknown share email is retained and the error is localized', async () => {
  const u = userEvent.setup()
  mount()
  await u.click(await screen.findByRole('button', { name: 'Chia sẻ' }))
  await u.click(screen.getByRole('button', { name: 'Một người' }))
  const input = screen.getByRole('textbox', { name: 'Email đã đăng ký' })
  await u.type(input, 'unknown@example.com')
  await u.click(screen.getByRole('button', { name: 'Chia sẻ cuộc họp' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'Không tìm thấy người dùng',
  )
  expect(input).toHaveValue('unknown@example.com')
})
it('FE-21: no groups provides a link to create one', async () => {
  server.use(
    http.get('*/api/v1/groups', () => HttpResponse.json({ items: [] })),
  )
  const u = userEvent.setup()
  mount()
  await u.click(await screen.findByRole('button', { name: 'Chia sẻ' }))
  expect(await screen.findByRole('link', { name: 'Tạo nhóm' })).toHaveAttribute(
    'href',
    '/groups',
  )
})
it('FE-21: scope in the URL opens the shared list without the create button', async () => {
  const u = userEvent.setup()
  mount('/meetings?scope=shared')
  expect(
    await screen.findByRole('link', { name: /Rà soát nội dung tháng 12/ }),
  ).toBeInTheDocument()
  expect(
    screen.queryByRole('link', { name: 'Cuộc họp mới' }),
  ).not.toBeInTheDocument()
  expect(screen.getByText('Chia sẻ bởi Chị Lan')).toBeInTheDocument()
  await u.click(screen.getByRole('button', { name: 'Của tôi' }))
  expect(
    await screen.findByRole('link', { name: 'Cuộc họp mới' }),
  ).toBeInTheDocument()
})
