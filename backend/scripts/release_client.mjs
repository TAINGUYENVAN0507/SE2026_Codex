// Chạy trên web tạm do release_lab tạo. Dùng Node 24 và Playwright của frontend.
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { syntheticWav } from '../../frontend/e2e/audio.ts'

const require = createRequire(new URL('../../frontend/package.json', import.meta.url))
const { chromium, expect } = require('@playwright/test')
const browser = await chromium.launch()
try {
  const page = await browser.newPage({ baseURL: 'http://127.0.0.1:18094' })
  await page.goto('/login')
  await page.getByLabel('Email', { exact: true }).fill(process.env.TEST_EMAIL)
  await page.getByLabel('Mật khẩu', { exact: true }).fill(process.env.TEST_PASSWORD)
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
  const newMeeting = page.getByRole('link', { name: /Cuộc họp mới/ }).first()
  await expect(newMeeting).toBeVisible()
  // Trang đăng nhập cũng đọc /config, nên chỉ làm hỏng lần đọc của trang tải lên.
  await page.route('**/api/v1/config', route => route.fulfill({ status: 503 }), { times: 1 })
  await newMeeting.click()
  await expect(page.getByText(/Không tải được giới hạn upload/)).toBeVisible()
  await expect(page.getByRole('button', { name: 'Chọn file trên máy' })).toBeDisabled()
  await page.getByRole('button', { name: 'Thử tải lại cấu hình' }).click()

  async function submit() {
    // Trang bỏ qua file chọn trước khi có giới hạn từ /config, nên sau reload phải chờ.
    await expect(page.getByText(/tối đa 7 MB/)).toBeVisible()
    await page.getByLabel('Chọn file audio').setInputFiles(syntheticWav(5))
    await page.getByRole('checkbox', { name: /Tôi xác nhận đã có sự đồng ý/ }).check()
    const result = page.waitForResponse(r =>
      r.request().method() === 'POST' && r.url().endsWith('/api/v1/meetings'))
    await page.getByRole('button', { name: 'Tạo biên bản' }).click()
    return result
  }

  // Giữ nguyên multipart nhưng làm hỏng WAV đầu tiên trước khi gửi tới nginx.
  await page.route('**/api/v1/meetings', route => {
    const body = route.request().postDataBuffer()
    const offset = body.indexOf('RIFF')
    assert.ok(offset > 0)
    body.fill(0, offset, offset + 44)
    return route.continue({ postData: body })
  }, { times: 1 })
  const failed = await submit()
  assert.equal((await failed.json()).error.code, 'AUDIO_INVALID')
  await expect(page.getByRole('alert')).toContainText(/không hợp lệ|không thể đọc/)
  await page.reload()
  const created = await submit()
  assert.equal(created.status(), 201)
  await page.waitForURL(/\/meetings\/[0-9a-f-]+$/)
  await page.locator('.notes-tabs').getByText('Tóm tắt', { exact: true }).click()
  await expect(page.getByText(/Tính năng tóm tắt hiện chưa được bật/)).toBeVisible({
    timeout: 60000,
  })
  console.log('Chromium', browser.version(), 'đạt')
} finally {
  await browser.close()
}
