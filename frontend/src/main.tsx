import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter } from 'react-router-dom'
import { isNativeApp } from './features/native/app'

import App from './App'
import { usesMockApi } from './api/mockMode'
import { AppProviders } from './app/AppProviders'
import './index.css'
import './mobile.css'

async function startApp() {
  // `import.meta.env.DEV` phải đứng trực tiếp ở đây: Vite thay nó bằng `false` khi build
  // production nên bỏ hẳn import MSW và fixture khỏi bundle (Docker build không có fixture).
  if (import.meta.env.DEV && usesMockApi()) {
    const { worker } = await import('./mocks/browser')
    await worker.start({ onUnhandledRequest: 'bypass' })
  }

  // Bộ chặn điều hướng của React Router cần data router để xử lý cả thao tác quay lại.
  const router = isNativeApp()
    ? createBrowserRouter([{ path: '*', element: <App /> }])
    : undefined
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <AppProviders router={router}>{!router && <App />}</AppProviders>
    </StrictMode>,
  )
}

void startApp()
