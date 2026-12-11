import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import App from './App'
import { usesMockApi } from './api/mockMode'
import { AppProviders } from './app/AppProviders'
import './index.css'

async function startApp() {
  // `import.meta.env.DEV` phải đứng trực tiếp ở đây: Vite thay nó bằng `false` khi build
  // production nên bỏ hẳn import MSW và fixture khỏi bundle (Docker build không có fixture).
  if (import.meta.env.DEV && usesMockApi()) {
    const { worker } = await import('./mocks/browser')
    await worker.start({ onUnhandledRequest: 'bypass' })
  }

  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <AppProviders>
        <App />
      </AppProviders>
    </StrictMode>,
  )
}

void startApp()
