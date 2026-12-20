import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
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
import { DemoStore } from './DemoStore'
import userMe from '../../../../contracts/fixtures/api/user_me.json'
import config from '../../../../contracts/fixtures/api/config.json'
import { AudioPlayer } from '../audio/AudioPlayer'
const server = setupServer(...handlers)
const clients: QueryClient[] = []
function mount(node: React.ReactNode, fresh = 0, initialEntries = ['/']) {
  const client = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
        gcTime: 300000,
        staleTime: fresh,
        refetchOnWindowFocus: false,
      },
    },
  })
  clients.push(client)
  client.setQueryData(['me'], userMe)
  client.setQueryData(['config'], config)
  return {
    client,
    ...render(
      <QueryClientProvider client={client}>
        <DemoStore>
          <MemoryRouter initialEntries={initialEntries}>{node}</MemoryRouter>
        </DemoStore>
      </QueryClientProvider>,
    ),
  }
}
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
beforeEach(() => {
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
  vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:hardening')
  vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
})
afterEach(async () => {
  cleanup()
  for (const client of clients.splice(0)) {
    await client.cancelQueries()
    client.clear()
  }
  server.resetHandlers()
  resetMockMeetings()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})
afterAll(() => server.close())
it('A15: a successful retry should clear the previous playback error', async () => {
  vi.spyOn(HTMLMediaElement.prototype, 'play')
    .mockRejectedValueOnce(new Error('temporary'))
    .mockResolvedValueOnce(undefined)
  mount(
    <AudioPlayer
      src="/sample.wav"
      duration={30}
      onPosition={() => {}}
      onFile={() => {}}
    />,
  )
  const u = userEvent.setup()
  await u.click(screen.getByRole('button', { name: 'Phát audio', exact: true }))
  await screen.findByRole('alert')
  await u.click(screen.getByRole('button', { name: 'Phát audio', exact: true }))
  await screen.findByRole('button', { name: 'Tạm dừng', exact: true })
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})
