import { useEffect, useState } from 'react'
import { isNativeApp, meetingApp, type AppInfo } from './app'

/** Chỉ hiện khi web chạy trong app điện thoại. */
export function AppSection({ compact = false, disabled = false } = {}) {
  const [info, setInfo] = useState<AppInfo | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!isNativeApp()) return
    let active = true
    meetingApp
      .info()
      .then((value) => active && setInfo(value))
      .catch(() => undefined)
    return () => {
      active = false
    }
  }, [])
  if (!info) return null
  const controls = (
    <>
      <button
        type="button"
        className="button secondary"
        disabled={disabled}
        onClick={() =>
          void meetingApp
            .clearServer()
            .catch(() =>
              setError('Chưa đổi được máy chủ. Hãy dừng ghi âm rồi thử lại.'),
            )
        }
      >
        Đổi máy chủ
      </button>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
    </>
  )
  if (compact)
    return (
      <div className="login-server">
        <span>Máy chủ · {info.server_url}</span>
        {controls}
      </div>
    )
  return (
    <section className="settings-section" aria-labelledby="app-heading">
      <h2 id="app-heading">Ứng dụng</h2>
      <dl className="settings-profile">
        <div>
          <dt>Máy chủ</dt>
          <dd>{info.server_url}</dd>
        </div>
        <div>
          <dt>Phiên bản</dt>
          <dd>{info.version}</dd>
        </div>
      </dl>
      {controls}
    </section>
  )
}
