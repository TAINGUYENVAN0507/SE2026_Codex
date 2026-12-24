import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { listConversations } from '../../api/client'
import { groupError } from '../groups/feedback'
export function OpenGroupConversation({ groupId }: { groupId: string }) {
  const navigate = useNavigate(),
    [busy, setBusy] = useState(false),
    [error, setError] = useState('')
  async function open() {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      const result = await listConversations(),
        c = result.items.find((c) => c.group_id === groupId)
      if (c) navigate('/messages/' + c.id)
      else setError('Chưa mở được hội thoại nhóm. Hãy thử lại.')
    } catch (cause) {
      setError(groupError(cause))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="group-chat-entry">
      <button
        className="button secondary"
        disabled={busy}
        onClick={() => void open()}
      >
        {busy ? 'Đang mở…' : 'Mở hội thoại nhóm'}
      </button>
      {error && (
        <p role="alert" className="form-error">
          {error}
        </p>
      )}
    </div>
  )
}
