import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, fireEvent } from '@testing-library/react'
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
function guarded() {
  const event = new Event('beforeunload', { cancelable: true })
  window.dispatchEvent(event)
  return event.defaultPrevented
}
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
function uploadPage(name = 'ban-ghi.wav') {
  vi.stubGlobal('XMLHttpRequest', UploadXHR)
  UploadXHR.all = []
  mount(<NewMeetingPage />)
  fireEvent.change(screen.getByLabelText('Chọn file audio'), {
    target: { files: [new File(['synthetic'], name, { type: 'audio/wav' })] },
  })
}
it('A12: an upload in progress should warn before F5 discards it', async () => {
  uploadPage()
  const u = userEvent.setup()
  await u.click(screen.getByRole('checkbox', { name: /Tôi xác nhận/ }))
  await u.click(
    screen.getByRole('button', { name: 'Tạo biên bản', exact: true }),
  )
  expect(UploadXHR.all).toHaveLength(1)
  expect(guarded()).toBe(true)
})

it('A16: upload cancellation should not leave the page guarded', async () => {
  uploadPage()
  const u = userEvent.setup()
  await u.click(screen.getByRole('checkbox', { name: /Tôi xác nhận/ }))
  await u.click(
    screen.getByRole('button', { name: 'Tạo biên bản', exact: true }),
  )
  await u.click(
    screen.getByRole('button', { name: 'Hủy tải lên', exact: true }),
  )
  expect(guarded()).toBe(false)
})
