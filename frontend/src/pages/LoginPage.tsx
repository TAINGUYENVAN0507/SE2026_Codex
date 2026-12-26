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
    <AuthLayout
      title="Chào mừng trở lại"
      description="Đăng nhập vào không gian cuộc họp của bạn."
    >
      <form
        className="bbauth-form"
        method="post"
        aria-busy={submitting}
        onSubmit={(e) => {
          e.preventDefault()
          void submit()
        }}
      >
        {sessionExpired && (
          <p className="bbauth-message" role="alert">
            Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại để tiếp tục.
          </p>
        )}
        <div className="bbauth-field">
          <label className="bbauth-label" htmlFor="login-email">
            Email
          </label>
          <input
            id="login-email"
            className="bbauth-input"
            type="email"
            name="email"
            placeholder="ten@congty.vn"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            disabled={submitting}
          />
        </div>
        <div className="bbauth-field">
          <label className="bbauth-label" htmlFor="login-password">
            Mật khẩu
          </label>
          <PasswordInput
            id="login-password"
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
        </div>
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        <button className="bbauth-submit" type="submit" disabled={submitting}>
          {submitting ? 'Đang đăng nhập…' : 'Đăng nhập'}
          {submitting ? (
            <span className="bbauth-spinner" aria-hidden="true" />
          ) : (
            <ArrowRightIcon size={20} aria-hidden="true" />
          )}
        </button>
      </form>
      <p className="bbauth-footer">
        {registration === 'closed' && 'Tài khoản do quản trị viên cung cấp.'}
        {registration === 'open' && (
          <>
            Chưa có tài khoản?{' '}
            <Link
              className="bbauth-link"
              to={{
                pathname: '/register',
                search: searchParams.toString(),
              }}
            >
              Tạo tài khoản
            </Link>
          </>
        )}
      </p>
      <AppSection compact disabled={submitting} />
    </AuthLayout>
  )
}
