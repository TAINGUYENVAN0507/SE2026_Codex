import { cleanup, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { setupServer } from 'msw/node'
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
it('FE-21: a viewer can read and play while owner editing controls are absent', async () => {
  mount('/meetings/' + shared.items[0].id)
  await screen.findByText(/Được chia sẻ bởi Chị Lan/)
  expect(
    screen.getByRole('textbox', { name: 'Tìm trong transcript' }),
  ).toBeInTheDocument()
  for (const name of [
    /Đổi tên/,
    /Sửa đoạn/,
    /Xóa cuộc họp/,
    /^Chia sẻ$/,
    /Chọn audio/,
  ])
    expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: /^Phát/ })).toBeInTheDocument()
  const u = userEvent.setup()
  await u.click(screen.getAllByRole('button', { name: 'Công việc' }).at(-1)!)
  await screen.findAllByText(/Cần làm/)
  expect(
    screen.queryByRole('checkbox', { name: /Hoàn thành:/ }),
  ).not.toBeInTheDocument()
})
