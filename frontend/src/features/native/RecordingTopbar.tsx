import { useState, type RefObject } from 'react'
import { useBlocker } from 'react-router-dom'
import { Dialog } from '../../components/Dialog'
import { Topbar } from '../../components/Topbar'

/** Hỏi trước khi rời trang hoặc gửi yêu cầu đăng xuất. Phiên đã hết hạn vẫn phải được dọn ngay. */
export function RecordingTopbar({
  dirty,
  recording,
  saved,
}: {
  dirty: boolean
  recording: boolean
  saved: RefObject<boolean>
}) {
  const [signOut, setSignOut] = useState<(() => void) | null>(null)
  const blocker = useBlocker(
    ({ currentLocation, nextLocation, historyAction }) =>
      dirty &&
      !saved.current &&
      !(historyAction === 'REPLACE' && nextLocation.pathname === '/login') &&
      currentLocation.pathname !== nextLocation.pathname,
  )
  function stay() {
    setSignOut(null)
    blocker.reset?.()
  }
  function leave() {
    if (signOut) {
      stay()
      signOut()
    } else {
      blocker.proceed?.()
    }
  }
  return (
    <>
      <Topbar
        onRequestSignOut={
          dirty ? (proceed) => setSignOut(() => proceed) : undefined
        }
      />
      {(signOut || blocker.state === 'blocked') && (
        <Dialog
          title={
            signOut ? 'Đăng xuất và bỏ bản ghi?' : 'Rời trang và bỏ bản ghi?'
          }
          onClose={stay}
        >
          <p>
            {recording
              ? 'Micro sẽ dừng và phần đã ghi sẽ bị xóa.'
              : 'Bản ghi chưa tải lên xong. Nếu rời trang, bạn sẽ mất bản ghi này.'}
          </p>
          <div className="delete-actions">
            <button type="button" className="button secondary" onClick={stay}>
              Ở lại
            </button>
            <button type="button" className="button danger" onClick={leave}>
              Bỏ bản ghi
            </button>
          </div>
        </Dialog>
      )}
    </>
  )
}
