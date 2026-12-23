import { http, HttpResponse } from 'msw'
import userMe from '../../../contracts/fixtures/api/user_me.json'

let session: typeof userMe | null = null

export function resetMockAuth() {
  session = null
}

export const authHandlers = [
  http.post('*/api/v1/auth/login', async ({ request }) => {
    const body = (await request.json()) as { email?: string; password?: string }
    // Thông tin giả dành riêng cho MSW, không phải tài khoản backend.
    if (body.email !== userMe.user.email || body.password !== 'demo-password')
      return HttpResponse.json(
        {
          error: {
            code: 'INVALID_CREDENTIALS',
            message: 'Email hoặc mật khẩu không chính xác.',
            details: null,
            request_id: null,
          },
        },
        { status: 401 },
      )
    session = userMe
    return HttpResponse.json(session)
  }),
  http.post('*/api/v1/auth/register', async ({ request }) => {
    const body = (await request.json()) as {
      email: string
      display_name: string
    }
    if (body.email === userMe.user.email)
      return HttpResponse.json(
        {
          error: {
            code: 'EMAIL_ALREADY_REGISTERED',
            message: 'Email này đã có tài khoản.',
            details: null,
            request_id: null,
          },
        },
        { status: 409 },
      )
    session = {
      user: {
        ...userMe.user,
        email: body.email,
        display_name: body.display_name,
      },
    }
    return HttpResponse.json(session, { status: 201 })
  }),
  http.get('*/api/v1/auth/me', () =>
    session
      ? HttpResponse.json(session)
      : HttpResponse.json(
          {
            error: {
              code: 'UNAUTHENTICATED',
              message: 'Bạn chưa đăng nhập.',
              details: null,
              request_id: null,
            },
          },
          { status: 401 },
        ),
  ),
  http.post('*/api/v1/auth/logout', () => {
    session = null
    return new HttpResponse(null, { status: 204 })
  }),
]
