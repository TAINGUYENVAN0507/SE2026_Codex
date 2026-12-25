import { defineConfig, devices } from '@playwright/test'
import { configureStorage } from './e2e/storage.mjs'

// Config được nạp ở launcher và worker: dùng chung một đường dẫn, stack mới tạo thư mục.
configureStorage()

const scenario = process.env.FAKE_SCENARIO || 'slow'
const cases: Record<string, string[]> = {
  slow: [
    'flows/sharing.spec.ts',
    'flows/chat.spec.ts',
    'flows/login.spec.ts',
    'flows/sign-up.spec.ts',
    'flows/touch-inputs.spec.ts',
    'flows/phone.spec.ts',
    'flows/keyboard.spec.ts',
    'flows/upload.spec.ts',
    'flows/upload-reused-key.spec.ts',
    'flows/edit.spec.ts',
    'flows/rerun-edit-refused.spec.ts',
    'flows/meeting-list-rerun.spec.ts',
    'flows/summary-edit.spec.ts',
    'flows/summary-edit-rerun.spec.ts',
    'flows/two-tab-task.spec.ts',
    'flows/two-tab-task-assignee.spec.ts',
    'flows/two-tab-summary.spec.ts',
    'flows/evidence-seek.spec.ts',
    'flows/delete.spec.ts',
    'flows/export.spec.ts',
    'flows/export-evidence.spec.ts',
    'flows/settings.spec.ts',
    'flows/accessibility.spec.ts',
    'flows/rerun-states-accessibility.spec.ts',
    'flows/delete-account.spec.ts',
    'flows/retention.spec.ts',
    'flows/missing-audio.spec.ts',
    'privacy/*.spec.ts',
  ],
  summary_fail_once: ['flows/summary-retry-success.spec.ts'],
  permanent: ['flows/permanent.spec.ts'],
  transient_once: ['flows/retry.spec.ts'],
  summary_fail: [
    'flows/partial.spec.ts',
    'flows/expired-summary-retry.spec.ts',
  ],
}
if (!cases[scenario]) throw new Error(`Kịch bản E2E không hợp lệ: ${scenario}`)

export default defineConfig({
  testDir: './e2e',
  testMatch: cases[scenario],
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  timeout: 120_000,
  expect: { timeout: 20_000 },
  reporter: [
    ['list'],
    ['html', { open: 'never' }],
    ['./e2e/storage-reporter.mjs'],
  ],
  use: {
    baseURL: 'http://127.0.0.1:14173',
    serviceWorkers: 'block',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    permissions: ['microphone'],
  },
  projects: [
    {
      name: 'chromium',
      use: {
        ...devices['Desktop Chrome'],
        launchOptions: {
          args: [
            '--use-fake-device-for-media-stream',
            '--use-fake-ui-for-media-stream',
          ],
        },
      },
    },
  ],
  webServer: {
    command:
      process.platform === 'win32'
        ? 'node e2e/stack.mjs'
        : 'bash e2e/start-stack.sh',
    url: 'http://127.0.0.1:14173/api/v1/health',
    reuseExistingServer: false,
    timeout: 180_000,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 10_000 },
  },
})
