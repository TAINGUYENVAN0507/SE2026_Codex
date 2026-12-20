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
import { NewMeetingPage } from '../../pages/NewMeetingPage'
import { validateAudioDuration } from '../audio/validation'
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
class UploadXHR {
  static all: UploadXHR[] = []
  upload = { onprogress: null }
  onload: null | (() => void) = null
  onerror = null
  onabort: null | (() => void) = null
  status = 0
  responseText = ''
  body?: FormData
  constructor() {
    UploadXHR.all.push(this)
  }
  open() {}
  setRequestHeader() {}
  send(body: FormData) {
    this.body = body
  }
  abort() {
    this.onabort?.()
  }
}
it('A18: a file already known to exceed the configured duration should not be submitted', async () => {
  vi.stubGlobal('XMLHttpRequest', UploadXHR)
  UploadXHR.all = []
  const v = mount(<NewMeetingPage />)
  act(() =>
    v.client.setQueryData(['config'], { ...config, max_duration_sec: 60 }),
  )
  fireEvent.change(screen.getByLabelText('Chọn file audio'), {
    target: {
      files: [
        new File(['synthetic'], 'two-minutes.wav', { type: 'audio/wav' }),
      ],
    },
  })
  const audio = v.container.querySelector('audio')!
  Object.defineProperty(audio, 'duration', { configurable: true, value: 120 })
  fireEvent.loadedMetadata(audio)
  await userEvent.click(screen.getByRole('checkbox', { name: /Tôi xác nhận/ }))
  expect(
    screen.getByRole('button', { name: 'Tạo biên bản', exact: true }),
  ).toBeDisabled()
})

it('allows the configured duration boundary and delegates unreadable metadata to the server', () => {
  expect(validateAudioDuration(60, 60)).toBeNull()
  expect(validateAudioDuration(60.01, 60)).toContain('vượt quá')
  expect(validateAudioDuration(Number.POSITIVE_INFINITY, 60)).toBeNull()
  expect(validateAudioDuration(Number.NaN, 60)).toBeNull()
})
