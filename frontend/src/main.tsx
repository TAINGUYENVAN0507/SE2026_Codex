import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import App from './App'
import { usesMockApi } from './api/mockMode'
import { AppProviders } from './app/AppProviders'
import './index.css'

async function startApp() {
  if (usesMockApi()) {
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
