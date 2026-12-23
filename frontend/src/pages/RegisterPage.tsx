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
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const confirmationRef = useRef<HTMLInputElement>(null)
  const loginLink = (
    <Link to={{ pathname: '/login', search: searchParams.toString() }}>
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
      <AuthLayout>
        <div className="login-form">
          <h2>Tạo tài khoản</h2>
          <p>
            Máy chủ này không mở tự đăng ký. Hãy liên hệ quản trị viên để được
            cấp tài khoản.
          </p>
          <p className="login-help">{loginLink}</p>
        </div>
      </AuthLayout>
    )

  return (
    <AuthLayout>
      <form
        className="login-form"
        onSubmit={(e) => {
          e.preventDefault()
          void submit()
        }}
      >
        <h2>Tạo tài khoản</h2>
        <p>Đăng ký xong là dùng được ngay.</p>
        <label className="field">
          <span>Tên hiển thị</span>
          <input
            type="text"
            name="name"
            placeholder="Nguyễn Văn An"
            autoComplete="name"
            required
            maxLength={100}
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
            disabled={submitting}
          />
        </label>
        <label className="field">
          <span>Email</span>
          <input
            type="email"
            name="email"
            placeholder="ban@example.com"
            autoComplete="email"
            required
            maxLength={255}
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
            name="new-password"
            placeholder="Ít nhất 8 ký tự"
            autoComplete="new-password"
            required
            minLength={8}
            maxLength={128}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            disabled={submitting}
          />
        </label>
        <label className="field">
          <span>Nhập lại mật khẩu</span>
          <input
            ref={confirmationRef}
            type={visible ? 'text' : 'password'}
            name="confirm-password"
            autoComplete="new-password"
            required
            maxLength={128}
            value={confirmation}
            onChange={(e) => setConfirmation(e.target.value)}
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
          {submitting ? 'Đang tạo tài khoản…' : 'Tạo tài khoản'}{' '}
          <ArrowRightIcon />
        </button>
        <p className="login-help">Đã có tài khoản? {loginLink}</p>
      </form>
    </AuthLayout>
  )
}
