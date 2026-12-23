import { cleanup, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { setupServer } from 'msw/node'
import { http, HttpResponse } from 'msw'
import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import { handlers, resetMockMeetings } from '../../mocks/handlers'
import { renderFeature } from '../../test/renderFeature'
const server = setupServer(...handlers)
const clients: ReturnType<typeof renderFeature>['client'][] = []
function mount() {
  const view = renderFeature('/groups')
  clients.push(view.client)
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
})
it('FE-21: lists groups and creates one without resetting other groups', async () => {
  const u = userEvent.setup()
  mount()
  await screen.findByRole('link', { name: /Nhóm sản phẩm/ })
  await u.type(
    screen.getByRole('textbox', { name: 'Tên nhóm mới' }),
    'Nhóm kiểm thử',
  )
  await u.click(screen.getByRole('button', { name: 'Tạo nhóm' }))
  expect(
    await screen.findByRole('link', { name: /Nhóm kiểm thử/ }),
  ).toHaveAttribute('href', expect.stringMatching(/^\/groups\//))
  expect(
    screen.getByRole('link', { name: /Nhóm sản phẩm/ }),
  ).toBeInTheDocument()
  expect(screen.getByRole('textbox', { name: 'Tên nhóm mới' })).toHaveValue('')
})
it('FE-21: an empty group list explains how to create a group', async () => {
  server.use(
    http.get('*/api/v1/groups', () => HttpResponse.json({ items: [] })),
  )
  mount()
  expect(
    await screen.findByRole('heading', { name: 'Chưa có nhóm nào' }),
  ).toBeInTheDocument()
})
it('FE-21: list failure is localized and can be retried', async () => {
  let fail = true
  server.use(
    http.get('*/api/v1/groups', () =>
      fail
        ? HttpResponse.json(
            {
              error: { code: 'INTERNAL_ERROR', message: 'PRIVATE_SERVER_TEXT' },
            },
            { status: 500 },
          )
        : HttpResponse.json({ items: [] }),
    ),
  )
  const u = userEvent.setup()
  mount()
  await screen.findByRole('alert')
  expect(screen.queryByText('PRIVATE_SERVER_TEXT')).not.toBeInTheDocument()
  fail = false
  await u.click(screen.getByRole('button', { name: 'Thử lại' }))
  expect(
    await screen.findByRole('heading', { name: 'Chưa có nhóm nào' }),
  ).toBeInTheDocument()
})
