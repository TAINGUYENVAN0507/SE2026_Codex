import {
  act,
  cleanup,
  fireEvent,
  screen,
  waitFor,
  within,
} from '@testing-library/react'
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
import shared from '../../../../contracts/fixtures/api/meeting_list_shared.json'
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
it('FE-21: viewer has no writes, AI original or history but can search and export current content', async () => {
  const forbidden = vi.fn()
  server.use(
    http.get('*/api/v1/meetings/:id/edits', () => {
      forbidden()
      return new HttpResponse(null, { status: 403 })
    }),
  )
  const u = userEvent.setup()
  mount('/meetings/' + shared.items[0].id)
  await screen.findByText(/Được chia sẻ bởi Chị Lan/)
  for (const name of [
    /Đổi tên/,
    /Sửa đoạn/,
    /Xóa cuộc họp/,
    /^Chia sẻ$/,
    /Lịch sử/,
    /Tạo lại/,
  ])
    expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
  expect(
    screen.queryByRole('checkbox', { name: 'Bản AI gốc' }),
  ).not.toBeInTheDocument()
  const text = screen.getByRole('textbox', { name: 'Tìm trong transcript' })
  fireEvent.change(text, { target: { value: 'không có kết quả này' } })
  expect(
    await screen.findByText('Không tìm thấy đoạn phù hợp'),
  ).toBeInTheDocument()
  await u.click(screen.getAllByRole('button', { name: 'Công việc' }).at(-1)!)
  await screen.findAllByText(/Cần làm/)
  expect(
    screen.queryByRole('checkbox', { name: /Hoàn thành:/ }),
  ).not.toBeInTheDocument()
  expect(
    screen.queryByRole('button', { name: /Thêm công việc|Sửa công việc/ }),
  ).not.toBeInTheDocument()
  await u.click(screen.getByRole('button', { name: 'Xuất biên bản' }))
  expect(
    within(
      screen.getByRole('combobox', { name: 'Phiên bản xuất' }),
    ).queryByRole('option', { name: 'Bản AI gốc' }),
  ).not.toBeInTheDocument()
  expect(forbidden).not.toHaveBeenCalled()
})
it('FE-21: revoking a share clears the visible meeting and cached transcript after the next read', async () => {
  const view = mount('/meetings/' + shared.items[0].id)
  await screen.findByText(/Được chia sẻ bởi Chị Lan/)
  server.use(
    http.get('*/api/v1/meetings/:id', () =>
      HttpResponse.json(
        {
          error: { code: 'MEETING_NOT_FOUND', message: 'PRIVATE_SERVER_TEXT' },
        },
        { status: 404 },
      ),
    ),
  )
  await act(async () => {
    await view.client.refetchQueries({
      queryKey: ['meeting', shared.items[0].id],
    })
  })
  expect(
    await screen.findByRole('heading', { name: /Không tìm thấy cuộc họp/ }),
  ).toBeInTheDocument()
  expect(
    screen.queryByRole('textbox', { name: 'Tìm trong transcript' }),
  ).not.toBeInTheDocument()
  expect(
    view.client.getQueryData(['transcript', shared.items[0].id]),
  ).toBeUndefined()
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

it('FE-21: a failed share list can retry and closing restores focus', async () => {
  server.use(
    http.get('*/api/v1/meetings/:id/shares', () =>
      HttpResponse.json(
        { error: { code: 'INTERNAL_ERROR', message: 'PRIVATE_SERVER_TEXT' } },
        { status: 500 },
      ),
    ),
  )
  const u = userEvent.setup()
  mount()
  await u.click(await screen.findByRole('button', { name: 'Chia sẻ' }))
  await screen.findByRole('button', { name: 'Tải lại lượt chia sẻ' })
  expect(screen.queryByText('PRIVATE_SERVER_TEXT')).not.toBeInTheDocument()
  server.use(
    http.get('*/api/v1/meetings/:id/shares', () =>
      HttpResponse.json({ items: [] }),
    ),
  )
  await u.click(screen.getByRole('button', { name: 'Tải lại lượt chia sẻ' }))
  await screen.findByText(/Chưa chia sẻ cho ai/)
  await u.click(screen.getByRole('button', { name: 'Đóng' }))
  expect(screen.getByRole('button', { name: 'Chia sẻ' })).toHaveFocus()
})
it('FE-21: a revoked summary also clears the whole viewer screen', async () => {
  const view = mount('/meetings/' + shared.items[0].id)
  await screen.findByText(/Được chia sẻ bởi Chị Lan/)
  await screen.findByRole('heading', { name: 'Tổng quan' })
  server.use(
    http.get('*/api/v1/meetings/:id/summary', () =>
      HttpResponse.json(
        {
          error: { code: 'MEETING_NOT_FOUND', message: 'PRIVATE_SERVER_TEXT' },
        },
        { status: 404 },
      ),
    ),
  )
  await act(async () => {
    await view.client.refetchQueries({
      queryKey: ['summary', shared.items[0].id],
    })
  })
  await screen.findByRole('heading', { name: /Không tìm thấy cuộc họp/ })
  expect(
    screen.queryByRole('textbox', { name: 'Tìm trong transcript' }),
  ).not.toBeInTheDocument()
  expect(screen.queryByText('PRIVATE_SERVER_TEXT')).not.toBeInTheDocument()
})

it('FE-21: shared search and pagination keep their scope and switching scope resets page one', async () => {
  const requests: { scope: string | null; page: number; q: string | null }[] =
    []
  server.use(
    http.get('*/api/v1/meetings', ({ request }) => {
      const url = new URL(request.url)
      const scope = url.searchParams.get('scope'),
        page = Number(url.searchParams.get('page') || 1),
        q = url.searchParams.get('q')
      requests.push({ scope, page, q })
      const count = page === 1 ? 10 : 1
      return HttpResponse.json({
        items: Array.from({ length: count }, (_, index) => ({
          ...shared.items[0],
          id: shared.items[0].id + '-' + page + '-' + index,
          title: `Kết quả ${page}-${index}`,
        })),
        total: 11,
        page,
        page_size: 10,
      })
    }),
  )
  const user = userEvent.setup()
  mount('/meetings?scope=shared')
  await screen.findByRole('link', { name: /Kết quả 1-0/ })
  await user.click(screen.getByRole('button', { name: 'Trang sau' }))
  await screen.findByRole('link', { name: /Kết quả 2-0/ })
  expect(requests.at(-1)).toMatchObject({ scope: 'shared', page: 2 })
  await user.type(
    screen.getByRole('textbox', { name: 'Tìm cuộc họp' }),
    'kiểm tra',
  )
  await waitFor(() =>
    expect(requests.at(-1)).toMatchObject({
      scope: 'shared',
      page: 1,
      q: 'kiểm tra',
    }),
  )
  await screen.findByRole('link', { name: /Kết quả 1-0/ })
  await user.click(screen.getByRole('button', { name: 'Trang sau' }))
  await screen.findByRole('link', { name: /Kết quả 2-0/ })
  await user.click(screen.getByRole('button', { name: 'Của tôi' }))
  await waitFor(() =>
    expect(requests.at(-1)).toMatchObject({
      scope: 'owned',
      page: 1,
      q: 'kiểm tra',
    }),
  )
  expect(
    await screen.findByRole('link', { name: 'Cuộc họp mới' }),
  ).toBeInTheDocument()
})
