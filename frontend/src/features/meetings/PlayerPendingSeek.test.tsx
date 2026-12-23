import { createRef } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, act, fireEvent } from '@testing-library/react'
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
import { AudioPlayer, type PlayerHandle } from '../audio/AudioPlayer'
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
it('A08: an evidence seek before metadata should survive metadata arrival', () => {
  const ref = createRef<PlayerHandle>()
  const v = mount(
    <AudioPlayer
      ref={ref}
      src="/sample.wav"
      duration={30}
      onPosition={() => {}}
      onFile={() => {}}
    />,
  )
  act(() => ref.current!.seek(12))
  const audio = v.container.querySelector('audio')!
  Object.defineProperty(audio, 'duration', { configurable: true, value: 30 })
  fireEvent.loadedMetadata(audio)
  expect(screen.getByRole('slider', { name: 'Tua bản ghi' })).toHaveValue('12')
})

it('clamps a pending seek to actual metadata and drops it for another source', () => {
  const ref = createRef<PlayerHandle>()
  const props = { duration: 300, onPosition: () => {}, onFile: () => {} }
  const view = render(<AudioPlayer {...props} src="/old.wav" ref={ref} />)
  const audio = view.container.querySelector('audio')!
  act(() => ref.current!.seek(200))
  Object.defineProperty(audio, 'duration', { configurable: true, value: 30 })
  fireEvent.loadedMetadata(audio)
  expect(audio.currentTime).toBe(30)
  act(() => ref.current!.seek(20))
  view.rerender(<AudioPlayer {...props} src="/new.wav" ref={ref} />)
  fireEvent.loadedMetadata(audio)
  expect(audio.currentTime).toBe(0)
})
