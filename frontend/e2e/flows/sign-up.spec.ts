import axe from 'axe-core'
import { randomUUID } from 'node:crypto'
import { test, expect, type Page, type TestInfo } from '@playwright/test'

// Không dùng fixture đăng nhập sẵn: tài khoản ở đây được tạo ngay trên giao diện.
async function expectAccessible(page: Page, info: TestInfo, name: string) {
  for (const width of [1280, 360]) {
    await page.setViewportSize({ width, height: 900 })
    await page.screenshot({ path: info.outputPath(`${name}-${width}.png`) })
    await page.addScriptTag({ content: axe.source })
    await page.evaluate(() => document.fonts.ready.then(() => undefined))
    const { violations } = await page.evaluate(async () =>
      (window as typeof window & { axe: typeof axe }).axe.run(document),
    )
    // Cùng mức chặn với accessibility.spec.ts.
    const blocking = violations.filter(
      (v) => v.impact === 'serious' || v.impact === 'critical',
    )
    expect(blocking.map((v) => [v.id, v.nodes.map((n) => n.target)])).toEqual(
      [],
    )
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true)
  }
  await page.setViewportSize({ width: 1280, height: 900 })
}

async function fillSignUp(page: Page, email: string, password: string) {
  await page.getByLabel('Tên hiển thị', { exact: true }).fill('Người Mới')
  await page.getByRole('textbox', { name: 'Email', exact: true }).fill(email)
  await page.getByLabel('Mật khẩu', { exact: true }).fill(password)
  await page.getByLabel('Nhập lại mật khẩu', { exact: true }).fill(password)
}

test('Đăng ký trên web, vào thẳng danh sách, đăng nhập lại bằng chính tài khoản đó', async ({
  page,
}, info) => {
  const email = `e2e-dang-ky-${randomUUID()}@example.com`
  const password = `mk-${randomUUID()}`

  await page.goto('/login')
  await expect(page.getByRole('link', { name: 'Tạo tài khoản' })).toBeVisible()
  // Không còn trừ hao cho dải "Bản xem thử", vốn chỉ có khi chạy với dữ liệu mẫu.
  expect(
    await page
      .locator('.login-page')
      .evaluate((e) => e.getBoundingClientRect().bottom >= innerHeight),
  ).toBe(true)
  await expectAccessible(page, info, 'login')
  await page.getByRole('link', { name: 'Tạo tài khoản' }).click()
  await expect(page).toHaveURL(/\/register$/)
  await expectAccessible(page, info, 'register')

  await fillSignUp(page, email, password)
  await page.getByRole('button', { name: 'Tạo tài khoản' }).click()
  await expect(page).toHaveURL(/\/meetings$/)
  await expect(
    page.getByRole('heading', { name: 'Cuộc họp', exact: true }),
  ).toBeVisible()
  const cookie = (await page.context().cookies()).find(
    (c) => c.name === 'session_token',
  )
  expect(cookie).toMatchObject({ httpOnly: true, sameSite: 'Lax' })
  const me = await page.request.get('/api/v1/auth/me')
  expect((await me.json()).user.email).toBe(email)
  const meetings = await page.request.get('/api/v1/meetings')
  expect((await meetings.json()).total).toBe(0)

  await page.getByRole('button', { name: 'Đăng xuất', exact: true }).click()
  await expect(page).toHaveURL(/\/login$/)

  // Gõ hoa thường khác lúc đăng ký vẫn vào được.
  await page
    .getByRole('textbox', { name: 'Email', exact: true })
    .fill(email.toUpperCase())
  await page.getByLabel('Mật khẩu', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
  await expect(page).toHaveURL(/\/meetings$/)
  await page.getByRole('button', { name: 'Đăng xuất', exact: true }).click()
  await expect(page).toHaveURL(/\/login$/)

  await page.goto('/register')
  await fillSignUp(page, email, password)
  await page.getByRole('button', { name: 'Tạo tài khoản' }).click()
  await expect(page.getByRole('alert')).toContainText(
    'Email này đã có tài khoản',
  )
  await expect(page).toHaveURL(/\/register$/)
})
