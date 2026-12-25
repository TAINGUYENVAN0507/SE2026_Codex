import { act, cleanup, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { setupServer } from 'msw/node'
import { http, HttpResponse } from 'msw'
import { afterAll, afterEach, beforeAll, expect, it, vi } from 'vitest'
import { handlers, resetMockMeetings } from '../../mocks/handlers'
import { renderFeature } from '../../test/renderFeature'

// Các danh sách do người khác thay đổi. App điện thoại không có nút tải lại trang, nên mở lại
// màn hình là phải thấy dữ liệu mới dù bản cũ vừa đọc xong.
const server = setupServer(...handlers)
let client: ReturnType<typeof renderFeature>['client']
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterAll(() => server.close())
afterEach(async () => {
  vi.useRealTimers()
  cleanup()
  await client.cancelQueries()
  client.clear()
  server.resetHandlers()
  resetMockMeetings()
})
function startEmpty(path: string, endpoint: string) {
  server.use(
    http.get(endpoint, () =>
      HttpResponse.json({ items: [], total: 0, page: 1, page_size: 10 }),
    ),
  )
  // Như app thật: dữ liệu dưới 30 giây coi là mới và còn giữ 5 phút sau khi rời trang.
  client = renderFeature(path, { staleTime: 30_000, gcTime: 300_000 }).client
}

it('FE-22: a conversation started by someone else shows when Messages is reopened', async () => {
  const user = userEvent.setup()
  startEmpty('/messages', '*/api/v1/conversations')
  await screen.findByRole('heading', { name: 'Chưa có hội thoại' })
  server.resetHandlers()
  await user.click(screen.getByRole('link', { name: 'Nhóm' }))
  await screen.findByRole('heading', { name: 'Nhóm' })
  await user.click(screen.getByRole('link', { name: /^Tin nhắn/ }))
  expect(await screen.findByRole('link', { name: /Chị Lan/ })).toBeVisible()
})

it('FE-21: a group someone added me to shows when Groups is reopened', async () => {
  const user = userEvent.setup()
  startEmpty('/groups', '*/api/v1/groups')
  await screen.findByRole('heading', { name: 'Chưa có nhóm nào' })
  server.resetHandlers()
  await user.click(screen.getByRole('link', { name: /^Tin nhắn/ }))
  await screen.findByRole('heading', { name: 'Tin nhắn' })
  await user.click(screen.getByRole('link', { name: 'Nhóm' }))
  expect(
    (await screen.findAllByRole('link', { name: /thành viên/ }))[0],
  ).toBeVisible()
})

it('FE-21: a meeting shared just now shows when the shared tab is reopened', async () => {
  const user = userEvent.setup()
  startEmpty('/meetings?scope=shared', '*/api/v1/meetings')
  await screen.findByText('0 cuộc họp')
  server.resetHandlers()
  await user.click(screen.getByRole('button', { name: 'Của tôi' }))
  await user.click(screen.getByRole('button', { name: 'Được chia sẻ với tôi' }))
  expect(
    await screen.findByRole('link', { name: /Rà soát nội dung tháng 12/ }),
  ).toBeVisible()
})

it('FE-21: the open shared tab picks up a new meeting on its own', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  startEmpty('/meetings?scope=shared', '*/api/v1/meetings')
  await screen.findByText('0 cuộc họp')
  server.resetHandlers()
  await act(() => vi.advanceTimersByTimeAsync(15_000))
  expect(
    await screen.findByRole('link', { name: /Rà soát nội dung tháng 12/ }),
  ).toBeVisible()
})
