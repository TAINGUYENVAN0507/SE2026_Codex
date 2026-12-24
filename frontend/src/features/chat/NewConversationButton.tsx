import { useRef, useState } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { createConversation } from '../../api/client'
import { Dialog } from '../../components/Dialog'
import { groupError } from '../groups/feedback'
export function NewConversationButton() {
  const location = useLocation(),
    state = location.state as { meetingId?: unknown } | null
  const navigate = useNavigate(),
    client = useQueryClient(),
    trigger = useRef<HTMLButtonElement>(null)
  const [open, setOpen] = useState(false),
    [email, setEmail] = useState(''),
    [busy, setBusy] = useState(false),
    [error, setError] = useState('')
  async function submit(event: React.FormEvent) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setError('')
    try {
      const c = await createConversation(email.trim())
      await client.invalidateQueries({ queryKey: ['conversations'] })
      setOpen(false)
      setEmail('')
      navigate('/messages/' + c.id, {
        state:
          typeof state?.meetingId === 'string'
            ? { meetingId: state.meetingId }
            : undefined,
      })
    } catch (cause) {
      setError(groupError(cause))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <button
        ref={trigger}
        className="button secondary small"
        onClick={() => {
          setError('')
          setOpen(true)
        }}
      >
        Tin nhắn mới
      </button>
      {open && (
        <Dialog
          title="Tin nhắn mới"
          onClose={() => {
            if (!busy) setOpen(false)
          }}
          returnFocusRef={trigger}
        >
          <form onSubmit={(e) => void submit(e)} className="chat-new-form">
            <p className="dialog-description">
              Nhập email đã đăng ký của người bạn muốn trao đổi.
            </p>
            <label className="field-label" htmlFor="chat-email">
              Email người nhận
            </label>
            <input
              id="chat-email"
              type="email"
              autoComplete="email"
              required
              maxLength={255}
              value={email}
              disabled={busy}
              onChange={(e) => setEmail(e.target.value)}
            />
            {error && (
              <p className="form-error" role="alert">
                {error}
              </p>
            )}
            <div className="dialog-actions">
              <button
                type="button"
                className="button secondary"
                disabled={busy}
                onClick={() => setOpen(false)}
              >
                Hủy
              </button>
              <button className="button primary" disabled={busy}>
                {busy ? 'Đang mở…' : 'Mở hội thoại'}
              </button>
            </div>
          </form>
        </Dialog>
      )}
    </>
  )
}
