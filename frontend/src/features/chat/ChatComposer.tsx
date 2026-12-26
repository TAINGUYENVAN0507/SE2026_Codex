import { useRef, type ReactNode } from 'react'
export const MESSAGE_MAX_LENGTH = 2000
export function ChatComposer({
  value,
  onChange,
  onSubmit,
  busy,
  retrySeconds,
  disabled = false,
  children,
}: {
  value: string
  onChange: (text: string) => void
  onSubmit: () => void
  busy: boolean
  retrySeconds: number
  disabled?: boolean
  children?: ReactNode
}) {
  const composing = useRef(false),
    count = Array.from(value).length,
    tooLong = count > MESSAGE_MAX_LENGTH
  const sendLabel = busy ? 'Đang gửi…' : 'Gửi tin'
  return (
    <form
      className="chat-composer"
      onSubmit={(e) => {
        e.preventDefault()
        if (!busy && !disabled && !retrySeconds && !tooLong && value.trim())
          onSubmit()
      }}
    >
      <label className="sr-only" htmlFor="chat-compose">
        Nội dung tin nhắn
      </label>
      <textarea
        id="chat-compose"
        placeholder="Viết tin nhắn…"
        rows={2}
        value={value}
        disabled={busy || disabled}
        aria-invalid={tooLong}
        aria-describedby="chat-compose-help"
        onChange={(e) => onChange(e.target.value)}
        onCompositionStart={() => {
          composing.current = true
        }}
        onCompositionEnd={() => {
          composing.current = false
        }}
        onKeyDown={(e) => {
          if (
            e.key === 'Enter' &&
            !e.shiftKey &&
            !e.nativeEvent.isComposing &&
            !composing.current &&
            e.keyCode !== 229
          ) {
            e.preventDefault()
            e.currentTarget.form?.requestSubmit()
          }
        }}
      />
      <div className="chat-composer-bottom">
        <p id="chat-compose-help" className={tooLong ? 'form-error' : ''}>
          {tooLong
            ? 'Tin nhắn vượt quá 2000 ký tự.'
            : `${count}/2000 · Enter gửi, Shift+Enter xuống dòng`}
        </p>
        <div className="chat-composer-actions">
          {children}
          <button
            className="button primary"
            aria-label={sendLabel}
            disabled={
              busy || disabled || retrySeconds > 0 || tooLong || !value.trim()
            }
          >
            {sendLabel}
          </button>
        </div>
      </div>
      {retrySeconds > 0 && (
        <p role="status" className="chat-rate-notice">
          Bạn gửi quá nhanh. Chờ {retrySeconds} giây để gửi lại. Nội dung vẫn
          được giữ.
        </p>
      )}
    </form>
  )
}
