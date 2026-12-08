import { useEffect } from 'react'

// Chỉ cảnh báo rời/tải lại tài liệu; không lưu bản nháp vào trình duyệt.
export function useUnsavedDraft(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return
    function warn(event: BeforeUnloadEvent) {
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])
}
