import axe from 'axe-core'
import { cleanup, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, expect, it, vi } from 'vitest'
import { handlers, resetMockMeetings } from '../../mocks/handlers'
import { renderFeature } from '../../test/renderFeature'
import fixture from '../../../../contracts/fixtures/api/conversation_list.json'
const server = setupServer(...handlers),
  clients: ReturnType<typeof renderFeature>['client'][] = []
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
it.each(['list', 'thread', 'new', 'picker'])(
  'FE-22: %s has no detectable DOM axe violations',
  async (kind) => {
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
    const view = renderFeature(
      kind === 'list' ? '/messages' : '/messages/' + fixture.items[0].id,
    )
    clients.push(view.client)
    if (kind === 'list') await screen.findByRole('link', { name: /Chị Lan/ })
    else await screen.findByText(/Em gửi anh biên bản/)
    const u = userEvent.setup()
    if (kind === 'new') {
      await u.click(screen.getByRole('button', { name: 'Tin nhắn mới' }))
      await screen.findByRole('textbox', { name: 'Email người nhận' })
    }
    if (kind === 'picker') {
      const button = screen.getByRole('button', { name: 'Đính kèm cuộc họp' })
      await waitFor(() => expect(button).toBeEnabled())
      await u.click(button)
      await screen.findAllByRole('radio')
    }
    // jsdom không đo được tương phản; E2E Chromium kiểm màu, focus và khung 375px.
    const result = await axe.run(document.body, {
      rules: { 'color-contrast': { enabled: false } },
    })
    expect(
      result.violations.map((v) => ({
        id: v.id,
        targets: v.nodes.map((n) => n.target),
      })),
    ).toEqual([])
  },
  15000,
)
