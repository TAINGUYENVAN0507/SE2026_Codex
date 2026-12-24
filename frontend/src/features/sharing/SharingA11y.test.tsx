import axe from 'axe-core'
import { cleanup, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, expect, it, vi } from 'vitest'
import { handlers, resetMockMeetings } from '../../mocks/handlers'
import { renderFeature } from '../../test/renderFeature'
import meeting from '../../../../contracts/fixtures/api/meeting_processing.json'
import shared from '../../../../contracts/fixtures/api/meeting_list_shared.json'
const server = setupServer(...handlers)
const clients: ReturnType<typeof renderFeature>['client'][] = []
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterAll(() => server.close())
afterEach(async () => {
  cleanup()
  for (const client of clients.splice(0)) {
    await client.cancelQueries()
    client.clear()
  }
  server.resetHandlers()
  resetMockMeetings()
  vi.restoreAllMocks()
})
it.each(['groups', 'share', 'viewer'])(
  'FE-21: %s has no detectable axe violations in its DOM',
  async (kind) => {
    vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
    const path =
      kind === 'groups'
        ? '/groups'
        : '/meetings/' + (kind === 'share' ? meeting.id : shared.items[0].id)
    const view = renderFeature(path)
    clients.push(view.client)
    if (kind === 'groups')
      await screen.findByRole('link', { name: /Nhóm sản phẩm/ })
    else if (kind === 'viewer')
      await screen.findByRole('heading', { name: 'Tổng quan' })
    else {
      const user = userEvent.setup()
      await user.click(await screen.findByRole('button', { name: 'Chia sẻ' }))
      await screen.findByRole('combobox', { name: 'Chọn nhóm' })
    }
    // jsdom không dựng layout; tương phản và khung 375px được kiểm riêng trên Chromium.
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
