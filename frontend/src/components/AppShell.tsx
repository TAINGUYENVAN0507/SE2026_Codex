import { useEffect } from 'react'
import { usePhonePreference } from './phonePreferences'
import { Outlet, useLocation } from 'react-router-dom'
import { RouteErrorBoundary } from './RouteErrorBoundary'
import { ConnectivityNotice } from './ConnectivityNotice'
import { usesMockApi } from '../api/mockMode'

export function AppShell() {
  const location = useLocation()
  const [dark] = usePhonePreference('dark')
  useEffect(() => {
    document.documentElement.dataset.phoneTheme = dark ? 'dark' : 'light'
    return () => {
      delete document.documentElement.dataset.phoneTheme
    }
  }, [dark])
  return (
    <>
      {/* Chỉ báo bản xem thử khi dữ liệu là dữ liệu mẫu; khi gọi API thật thì không có dải này. */}
      {usesMockApi() && (
        <div
          className="demo-strip"
          role="region"
          aria-label="Thông báo bản xem thử"
        >
          <span className="demo-indicator" />
          Bản xem thử{' '}
          <span className="demo-description">
            API mô phỏng bằng dữ liệu mẫu · không lưu lên máy chủ
          </span>
        </div>
      )}
      <ConnectivityNotice />
      <RouteErrorBoundary key={location.pathname}>
        <Outlet />
      </RouteErrorBoundary>
    </>
  )
}
