import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, act, fireEvent } from '@testing-library/react'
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
function deferred<T = void>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>((done) => {
    resolve = done
  })
  return { promise, resolve }
}
it('A09: a cancelled play request should not restore the playing state later', async () => {
  const wait = deferred()
  vi.spyOn(HTMLMediaElement.prototype, 'play').mockImplementation(
    () => wait.promise,
  )
  const v = mount(
    <AudioPlayer
      src="/sample.wav"
      duration={30}
      onPosition={() => {}}
      onFile={() => {}}
    />,
  )
  const u = userEvent.setup()
  await u.click(screen.getByRole('button', { name: 'Phát audio' }))
  fireEvent.play(v.container.querySelector('audio')!)
  await u.click(screen.getByRole('button', { name: 'Tạm dừng' }))
  fireEvent.pause(v.container.querySelector('audio')!)
  await act(async () => wait.resolve())
  expect(screen.getByRole('button', { name: 'Phát audio' })).toBeVisible()
})

it.each(['ended', 'error', 'source'])(
  'ignores a play promise after %s',
  async (reason) => {
    const pending = deferred()
    vi.spyOn(HTMLMediaElement.prototype, 'play').mockImplementation(
      () => pending.promise,
    )
    const props = {
      src: '/old.wav',
      duration: 30,
      onPosition: () => {},
      onFile: () => {},
    }
    const view = render(<AudioPlayer {...props} />)
    const audio = view.container.querySelector('audio')!
    await userEvent.click(screen.getByRole('button', { name: 'Phát audio' }))
    if (reason === 'ended') fireEvent.ended(audio)
    else if (reason === 'error') fireEvent.error(audio)
    else view.rerender(<AudioPlayer {...props} src="/new.wav" />)
    await act(async () => pending.resolve())
    expect(screen.getByRole('button', { name: 'Phát audio' })).toBeVisible()
  },
)
