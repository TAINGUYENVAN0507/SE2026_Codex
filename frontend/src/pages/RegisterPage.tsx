import { ArrowRightIcon } from '@phosphor-icons/react/dist/csr/ArrowRight'
import { useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { register } from '../api/client'
import { ApiError, isServiceBusy, serviceBusyMessage } from '../api/errors'
import { safeNext } from '../app/safeNext'
import { AuthLayout } from '../components/AuthLayout'
import { PasswordInput } from '../components/PasswordInput'
import { ME_QUERY_KEY } from '../features/auth/useMe'
import { useRegistration } from '../features/auth/useRegistration'

const EXPLAINED = [
  'EMAIL_ALREADY_REGISTERED',
  'REGISTRATION_DISABLED',
  'NETWORK_ERROR',
]

function errorText(cause: unknown): string {
  if (isServiceBusy(cause)) return serviceBusyMessage(cause)
  if (cause instanceof ApiError && EXPLAINED.includes(cause.code))
    return cause.message
  if (cause instanceof ApiError && cause.code === 'VALIDATION_ERROR')
    return 'Thông tin chưa hợp lệ. Hãy kiểm tra tên, email và mật khẩu (từ 8 ký tự).'
  return 'Không thể tạo tài khoản. Hãy thử lại.'
}

export function RegisterPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [searchParams] = useSearchParams()
  const registration = useRegistration()
  const [displayName, setDisplayName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [visible, setVisible] = useState(false)
  const [confirmationVisible, setConfirmationVisible] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const confirmationRef = useRef<HTMLInputElement>(null)
  const loginLink = (
    <Link
      className="bbauth-link"
      to={{ pathname: '/login', search: searchParams.toString() }}
    >
      Đăng nhập
    </Link>
  )

  async function submit() {
    if (submitting) return
    if (password !== confirmation) {
      setError('Hai mật khẩu chưa giống nhau.')
      confirmationRef.current?.focus()
      return
    }
    setSubmitting(true)
    setError('')
    try {
      const session = await register(email.trim(), displayName.trim(), password)
      queryClient.clear()
      queryClient.setQueryData(ME_QUERY_KEY, session)
      navigate(safeNext(searchParams.get('next')), { replace: true })
    } catch (cause) {
      setError(errorText(cause))
    } finally {
      setSubmitting(false)
    }
  }

  if (registration === 'closed')
    return (
      <AuthLayout
        compact
        title="Tạo tài khoản"
        description="Máy chủ này không mở tự đăng ký. Hãy liên hệ quản trị viên để được cấp tài khoản."
      >
        <p className="bbauth-footer">{loginLink}</p>
      </AuthLayout>
    )

  return (
    <AuthLayout
      compact
      title="Tạo tài khoản"
      description="Tạo không gian cuộc họp của bạn."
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
        <div className="bbauth-field">
          <label className="bbauth-label" htmlFor="register-name">
            Tên hiển thị
          </label>
          <input
            id="register-name"
            className="bbauth-input"
            type="text"
            name="name"
            placeholder="Tên mọi người sẽ thấy"
            autoComplete="name"
            required
            maxLength={100}
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
            disabled={submitting}
          />
        </div>
        <div className="bbauth-field">
          <label className="bbauth-label" htmlFor="register-email">
            Email
          </label>
          <input
            id="register-email"
            className="bbauth-input"
            type="email"
            name="email"
            placeholder="ten@congty.vn"
            autoComplete="username"
            required
            maxLength={255}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            disabled={submitting}
          />
        </div>
        <div className="bbauth-field">
          <label className="bbauth-label" htmlFor="register-password">
            Mật khẩu
          </label>
          <PasswordInput
            id="register-password"
            visible={visible}
            onToggle={() => setVisible((v) => !v)}
            name="new-password"
            placeholder="Nhập mật khẩu"
            autoComplete="new-password"
            required
            minLength={8}
            maxLength={128}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            disabled={submitting}
          />
        </div>
        <div className="bbauth-field">
          <label className="bbauth-label" htmlFor="register-confirmation">
            Nhập lại mật khẩu
          </label>
          <PasswordInput
            ref={confirmationRef}
            id="register-confirmation"
            label="mật khẩu nhập lại"
            visible={confirmationVisible}
            onToggle={() => setConfirmationVisible((v) => !v)}
            name="confirm-password"
            placeholder="Nhập lại mật khẩu"
            autoComplete="new-password"
            required
            maxLength={128}
            value={confirmation}
            onChange={(e) => setConfirmation(e.target.value)}
            disabled={submitting}
          />
        </div>
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        <button className="bbauth-submit" type="submit" disabled={submitting}>
          {submitting ? 'Đang tạo tài khoản…' : 'Tạo tài khoản'}
          {submitting ? (
            <span className="bbauth-spinner" aria-hidden="true" />
          ) : (
            <ArrowRightIcon size={20} aria-hidden="true" />
          )}
        </button>
      </form>
      <p className="bbauth-footer">Đã có tài khoản? {loginLink}</p>
    </AuthLayout>
  )
}
