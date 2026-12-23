import { cleanup, screen } from '@testing-library/react'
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
