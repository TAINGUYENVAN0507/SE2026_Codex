import { usePhone } from '../components/usePhone'
import { ArrowRightIcon } from '@phosphor-icons/react/dist/csr/ArrowRight'
import { useState } from 'react'
import {
  Link,
  useLocation,
  useNavigate,
  useSearchParams,
} from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { AuthLayout } from '../components/AuthLayout'
import { PasswordInput } from '../components/PasswordInput'
import { safeNext } from '../app/safeNext'
import { login } from '../api/client'
import { ApiError, isServiceBusy, serviceBusyMessage } from '../api/errors'
import { ME_QUERY_KEY } from '../features/auth/useMe'
import { useRegistration } from '../features/auth/useRegistration'
import { AppSection } from '../features/native/AppSection'

export function LoginPage() {
  const phone = usePhone()
  const navigate = useNavigate()
  const location = useLocation()
  const sessionExpired =
    (location.state as { sessionExpired?: boolean } | null)?.sessionExpired ===
    true
  const [searchParams] = useSearchParams()
  const [visible, setVisible] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const queryClient = useQueryClient()
  const registration = useRegistration()

  async function submit() {
    if (submitting) return
    setSubmitting(true)
    setError('')
    try {
      const session = await login(email.trim(), password)
      queryClient.clear()
      queryClient.setQueryData(ME_QUERY_KEY, session)
      setPassword('')
      navigate(safeNext(searchParams.get('next')), { replace: true })
    } catch (cause) {
      if (isServiceBusy(cause)) {
        setError(serviceBusyMessage(cause))
        return
      }
      if (cause instanceof ApiError && cause.code === 'INVALID_CREDENTIALS')
        setPassword('')
      setError(
        cause instanceof ApiError && cause.code === 'INVALID_CREDENTIALS'
          ? 'Email hoặc mật khẩu không chính xác.'
          : cause instanceof ApiError && cause.code === 'NETWORK_ERROR'
            ? 'Không thể kết nối máy chủ. Hãy kiểm tra mạng rồi thử lại.'
            : 'Không thể đăng nhập. Hãy thử lại.',
      )
    } finally {
      setSubmitting(false)
    }
  }
  return (
    <AuthLayout>
      <form
        className="login-form"
        onSubmit={(e) => {
          e.preventDefault()
          void submit()
        }}
      >
        <h2>Chào mừng trở lại</h2>
        <p>
          {phone
            ? 'Đăng nhập để mở thư viện cuộc họp.'
            : 'Đăng nhập vào không gian cuộc họp của bạn.'}
        </p>
        {sessionExpired && (
          <p className="form-error" role="alert">
            Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại để tiếp tục.
          </p>
        )}
        <label className="field">
          <span>Email</span>
          <input
            type="email"
            name="email"
            placeholder="ban@example.com"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            disabled={submitting}
          />
        </label>
        <label className="field">
          <span>Mật khẩu</span>
          <PasswordInput
            visible={visible}
            onToggle={() => setVisible((v) => !v)}
            name="password"
            placeholder="Nhập mật khẩu"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            disabled={submitting}
          />
        </label>
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        <button
          className="button primary login-submit"
          type="submit"
          disabled={submitting}
        >
          {submitting ? 'Đang đăng nhập…' : 'Đăng nhập'} <ArrowRightIcon />
        </button>
        <p className="login-help">
          {registration === 'closed' && 'Tài khoản do quản trị viên cung cấp.'}
          {registration === 'open' && (
            <>
              Chưa có tài khoản?{' '}
              <Link
                to={{
                  pathname: '/register',
                  search: searchParams.toString(),
                }}
              >
                {phone ? 'Đăng ký' : 'Tạo tài khoản'}
              </Link>
            </>
          )}
        </p>
        <AppSection compact disabled={submitting} />
      </form>
    </AuthLayout>
  )
}
