import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { http, HttpResponse } from 'msw'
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
import App from '../App'
import { handlers } from '../mocks/handlers'
import { resetMockAuth } from '../mocks/auth'
import { ME_QUERY_KEY } from '../features/auth/useMe'
import configFixture from '../../../contracts/fixtures/api/config.json'

const REGISTER = '*/api/v1/auth/register'
const server = setupServer(...handlers)
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
beforeEach(() => {
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
})
afterEach(() => {
  server.resetHandlers()
  resetMockAuth()
  vi.restoreAllMocks()
})
afterAll(() => server.close())

function renderAt(path = '/register') {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  client.setQueryData(['meetings', 'nguoi-dung-truoc'], 'dữ liệu cũ')
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return client
}

const password = () => screen.getByLabelText('Mật khẩu', { selector: 'input' })
const confirmation = () => screen.getByLabelText('Nhập lại mật khẩu')
const submitButton = () => screen.getByRole('button', { name: 'Tạo tài khoản' })

async function fill({ repeat = 'mat-khau-moi' } = {}) {
  const user = userEvent.setup()
  await user.type(await screen.findByLabelText('Tên hiển thị'), 'Bạn Mới')
  await user.type(screen.getByLabelText('Email'), 'moi@example.com')
  await user.type(password(), 'mat-khau-moi')
  await user.type(confirmation(), repeat)
  return user
}

function refuse(status: number, code: string, headers?: HeadersInit) {
  server.use(
    http.post(REGISTER, () =>
      HttpResponse.json(
        {
          error: {
            code,
            message: 'CANARY_RAW',
            details: null,
            request_id: null,
          },
        },
        { status, headers },
      ),
    ),
  )
}

it('đăng ký xong vào thẳng danh sách, bỏ dữ liệu của phiên trước', async () => {
  const storage = vi.spyOn(Storage.prototype, 'setItem')
  let sent: unknown
  server.events.on('request:start', ({ request }) => {
    if (request.url.endsWith('/auth/register'))
      void request
        .clone()
        .json()
        .then((body) => (sent = body))
  })
  const client = renderAt()
  const user = await fill()
  await user.click(submitButton())
  expect(
    await screen.findByRole('heading', { name: 'Cuộc họp' }),
  ).toBeInTheDocument()
  expect(sent).toEqual({
    email: 'moi@example.com',
    display_name: 'Bạn Mới',
    password: 'mat-khau-moi',
  })
  expect(client.getQueryData(ME_QUERY_KEY)).toMatchObject({
    user: { email: 'moi@example.com', display_name: 'Bạn Mới' },
  })
  expect(client.getQueryData(['meetings', 'nguoi-dung-truoc'])).toBeUndefined()
  expect(storage).not.toHaveBeenCalled()
  server.events.removeAllListeners()
})

it('giữ trang đích khi đi từ đăng nhập sang đăng ký', async () => {
  renderAt('/login?next=%2Fmeetings%2Fnew')
  const user = userEvent.setup()
  await user.click(await screen.findByRole('link', { name: 'Tạo tài khoản' }))
  await fill()
  await user.click(submitButton())
  expect(
    await screen.findByRole('heading', { name: 'Tạo cuộc họp mới' }),
  ).toBeInTheDocument()
})

it('không theo trang đích bên ngoài', async () => {
  renderAt('/register?next=%2F%2Fexample.com')
  const user = await fill()
  await user.click(submitButton())
  expect(
    await screen.findByRole('heading', { name: 'Cuộc họp' }),
  ).toBeInTheDocument()
})

it('hai mật khẩu khác nhau thì báo ngay, không gửi', async () => {
  let requests = 0
  server.use(
    http.post(REGISTER, () => {
      requests++
      return HttpResponse.error()
    }),
  )
  renderAt()
  const user = await fill({ repeat: 'mat-khau-khac' })
  await user.click(submitButton())
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'Hai mật khẩu chưa giống nhau.',
  )
  expect(confirmation()).toHaveFocus()
  expect(requests).toBe(0)
})

it.each([
  [409, 'EMAIL_ALREADY_REGISTERED', 'Email này đã có tài khoản'],
  [403, 'REGISTRATION_DISABLED', 'không mở tự đăng ký'],
  [422, 'VALIDATION_ERROR', 'Thông tin chưa hợp lệ'],
  [500, 'INTERNAL_SERVER_ERROR', 'Không thể tạo tài khoản. Hãy thử lại.'],
])('lỗi %i báo rõ và giữ nội dung đã nhập', async (status, code, text) => {
  refuse(status, code)
  renderAt()
  const user = await fill()
  await user.click(submitButton())
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent(text)
  expect(alert).not.toHaveTextContent('CANARY_RAW')
  expect(screen.getByLabelText('Email')).toHaveValue('moi@example.com')
  expect(password()).toHaveValue('mat-khau-moi')
})

it('máy chủ bận thì báo số giây', async () => {
  refuse(503, 'SERVICE_UNAVAILABLE', { 'Retry-After': '2' })
  renderAt()
  const user = await fill()
  await user.click(submitButton())
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'thử lại sau 2 giây',
  )
})

it('mất mạng thì báo không kết nối được', async () => {
  server.use(http.post(REGISTER, () => HttpResponse.error()))
  renderAt()
  const user = await fill()
  await user.click(submitButton())
  expect(
    await screen.findByText(/Không thể kết nối máy chủ. Hãy kiểm tra mạng/, {
      selector: '.form-error',
    }),
  ).toHaveAttribute('role', 'alert')
})

it('khóa nút trong lúc gửi', async () => {
  let finish!: () => void
  server.use(
    http.post(REGISTER, async () => {
      await new Promise<void>((resolve) => (finish = resolve))
      return HttpResponse.error()
    }),
  )
  renderAt()
  const user = await fill()
  await user.click(submitButton())
  expect(
    screen.getByRole('button', { name: 'Đang tạo tài khoản…' }),
  ).toBeDisabled()
  await waitFor(() => expect(finish).toBeDefined())
  finish()
  expect(
    await screen.findByText(/Không thể kết nối/, { selector: '.form-error' }),
  ).toBeInTheDocument()
  expect(submitButton()).toBeEnabled()
})

it('tắt đăng ký: hai trang cùng báo, không có form và link', async () => {
  server.use(
    http.get('*/api/v1/config', () =>
      HttpResponse.json({ ...configFixture, registration_enabled: false }),
    ),
  )
  renderAt()
  expect(
    await screen.findByText(/Máy chủ này không mở tự đăng ký/),
  ).toBeInTheDocument()
  expect(screen.queryByLabelText('Email')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('link', { name: 'Đăng nhập' }))
  expect(
    await screen.findByText('Tài khoản do quản trị viên cung cấp.'),
  ).toBeInTheDocument()
  expect(
    screen.queryByRole('link', { name: 'Tạo tài khoản' }),
  ).not.toBeInTheDocument()
})

it('không đọc được cấu hình thì vẫn cho đăng ký, API quyết định', async () => {
  server.use(http.get('*/api/v1/config', () => HttpResponse.error()))
  renderAt('/login')
  await userEvent.click(
    await screen.findByRole('link', { name: 'Tạo tài khoản' }),
  )
  expect(await screen.findByLabelText('Tên hiển thị')).toBeInTheDocument()
})
