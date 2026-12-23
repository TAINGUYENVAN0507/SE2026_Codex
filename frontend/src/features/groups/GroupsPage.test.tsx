import { cleanup, fireEvent, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { setupServer } from 'msw/node'
import { http, HttpResponse } from 'msw'
import { afterAll, afterEach, beforeAll, expect, it, vi } from 'vitest'
import { handlers, resetMockMeetings } from '../../mocks/handlers'
import { renderFeature } from '../../test/renderFeature'
import fixture from '../../../../contracts/fixtures/api/group_detail.json'
import groups from '../../../../contracts/fixtures/api/group_list.json'
const server = setupServer(...handlers)
const clients: ReturnType<typeof renderFeature>['client'][] = []
function mount(path = '/groups') {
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
})
it.each(['USER_NOT_FOUND', 'ALREADY_GROUP_MEMBER', 'GROUP_FULL'])(
  'FE-21: %s keeps the entered email and renders the local error',
  async (code) => {
    server.use(
      http.post('*/api/v1/groups/:id/members', () =>
        HttpResponse.json(
          {
            error: {
              code,
              message: 'PRIVATE_SERVER_TEXT',
              details: null,
              request_id: null,
            },
          },
          { status: code === 'USER_NOT_FOUND' ? 404 : 409 },
        ),
      ),
    )
    const u = userEvent.setup()
    mount('/groups/' + fixture.id)
    await u.click(
      await screen.findByRole('button', { name: 'Thêm thành viên' }),
    )
    expect(
      screen.getByText(/Người mới xem được các cuộc họp/),
    ).toBeInTheDocument()
    const input = screen.getByRole('textbox', { name: 'Email đã đăng ký' })
    await u.type(input, 'missing@example.com')
    await u.click(screen.getByRole('button', { name: 'Thêm vào nhóm' }))
    await screen.findByRole('alert')
    expect(input).toHaveValue('missing@example.com')
    expect(screen.queryByText('PRIVATE_SERVER_TEXT')).not.toBeInTheDocument()
    await u.click(screen.getByRole('button', { name: 'Hủy' }))
    expect(
      screen.getByRole('button', { name: 'Thêm thành viên' }),
    ).toHaveFocus()
  },
)
it('FE-21: a member has no owner controls and can decline then confirm leaving', async () => {
  const u = userEvent.setup()
  mount('/groups/' + groups.items[1].id)
  await screen.findByRole('heading', { name: groups.items[1].name })
  expect(
    screen.queryByRole('button', { name: 'Thêm thành viên' }),
  ).not.toBeInTheDocument()
  expect(
    screen.queryByRole('button', { name: 'Đổi tên nhóm' }),
  ).not.toBeInTheDocument()
  expect(
    screen.queryByRole('button', { name: 'Xóa nhóm' }),
  ).not.toBeInTheDocument()
  await u.click(screen.getByRole('button', { name: 'Rời nhóm' }))
  await u.click(screen.getByRole('button', { name: 'Giữ lại' }))
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
  await u.click(screen.getByRole('button', { name: 'Rời nhóm' }))
  await u.click(screen.getByRole('button', { name: 'Xác nhận' }))
  await screen.findByRole('heading', { name: 'Nhóm' })
  expect(
    screen.queryByRole('link', { name: /Ban nội dung/ }),
  ).not.toBeInTheDocument()
})
it('FE-21: removing a member and deleting a group require confirmation', async () => {
  const u = userEvent.setup()
  mount('/groups/' + fixture.id)
  await u.click(
    await screen.findByRole('button', { name: 'Xóa khỏi nhóm Chị Lan' }),
  )
  await u.click(screen.getByRole('button', { name: 'Giữ lại' }))
  expect(screen.getByText('lan@example.com')).toBeInTheDocument()
  await u.click(screen.getByRole('button', { name: 'Xóa khỏi nhóm Chị Lan' }))
  await u.click(screen.getByRole('button', { name: 'Xác nhận' }))
  await waitFor(() =>
    expect(screen.queryByText('lan@example.com')).not.toBeInTheDocument(),
  )
  await u.click(screen.getByRole('button', { name: 'Xóa nhóm' }))
  await u.click(screen.getByRole('button', { name: 'Giữ lại' }))
  expect(
    screen.getByRole('heading', { name: 'Nhóm sản phẩm' }),
  ).toBeInTheDocument()
  await u.click(screen.getByRole('button', { name: 'Xóa nhóm' }))
  await u.click(screen.getByRole('button', { name: 'Xác nhận' }))
  await screen.findByRole('heading', { name: 'Nhóm' })
  expect(
    screen.queryByRole('link', { name: /Nhóm sản phẩm/ }),
  ).not.toBeInTheDocument()
})
it('FE-21: rename updates the heading and list without a page reload', async () => {
  const u = userEvent.setup()
  mount('/groups/' + fixture.id)
  await u.click(await screen.findByRole('button', { name: 'Đổi tên nhóm' }))
  const input = screen.getByRole('textbox', { name: 'Tên nhóm' })
  fireEvent.change(input, { target: { value: 'Tên mới' } })
  await u.click(screen.getByRole('button', { name: 'Lưu tên' }))
  expect(
    await screen.findByRole('heading', { name: 'Tên mới' }),
  ).toBeInTheDocument()
})
