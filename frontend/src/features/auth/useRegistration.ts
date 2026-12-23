import { useEffect, useState } from 'react'
import { getConfig } from '../../api/client'

/**
 * Máy chủ có mở tự đăng ký không. Không dùng cache chung: ở trang đăng nhập cache phải trống,
 * để không còn gì của phiên trước. Đọc cấu hình lỗi thì coi như mở, API mới là nơi quyết định.
 */
export function useRegistration(): 'pending' | 'open' | 'closed' {
  const [state, setState] = useState<'pending' | 'open' | 'closed'>('pending')
  useEffect(() => {
    let active = true
    getConfig().then(
      (config) => {
        if (active) setState(config.registration_enabled ? 'open' : 'closed')
      },
      () => {
        if (active) setState('open')
      },
    )
    return () => {
      active = false
    }
  }, [])
  return state
}
