import { test, expect, login } from '../fixtures.js'
import type { Page } from '@playwright/test'

test.use({
  signedIn: undefined,
  viewport: { width: 390, height: 844 },
  hasTouch: true,
  isMobile: true,
})

/** Các ô nhập đang hiện mà iOS sẽ tự phóng to trang khi chạm vào (chữ dưới 16px). */
function zoomingFields(page: Page) {
  return page.evaluate(() =>
    [...document.querySelectorAll('input, select, textarea')]
      .filter(
        (field) =>
          field.getClientRects().length > 0 &&
          !['checkbox', 'radio', 'range', 'file'].includes(
            (field as HTMLInputElement).type,
          ) &&
          parseFloat(getComputedStyle(field).fontSize) < 16,
      )
      .map(
        (field) =>
          `${field.getAttribute('aria-label') ?? field.getAttribute('name') ?? field.className}: ${getComputedStyle(field).fontSize}`,
      ),
  )
}

test('FE-23: chạm vào ô nhập trên iPhone không làm trang bị phóng to', async ({
  page,
}, info) => {
  const found: Record<string, string[]> = {}
  const check = async (name: string) => {
    await page.screenshot({ path: info.outputPath(`${name}.png`) })
    found[name] = await zoomingFields(page)
  }

  await page.goto('/register')
  await expect(page.getByLabel('Email', { exact: true })).toBeVisible()
  await check('dang-ky')
  await page.goto('/login')
  await expect(page.getByLabel('Email', { exact: true })).toBeVisible()
  await check('dang-nhap')

  await login(page)
  await expect(
    page.getByRole('textbox', { name: 'Tìm cuộc họp' }),
  ).toBeVisible()
  await check('danh-sach')

  await page.goto('/meetings/new')
  await page.getByText('Tùy chọn cuộc họp').click()
  await check('tao-cuoc-hop')

  const { items } = await (await page.request.get('/api/v1/meetings')).json()
  await page.goto(`/meetings/${items[0].id}`)
  await page.getByRole('button', { name: 'Tùy chọn cuộc họp' }).click()
  await page.getByRole('button', { name: 'Bản chép', exact: true }).click()
  await page
    .getByRole('button', { name: /^Sửa đoạn / })
    .first()
    .click()
  await check('sua-transcript')
  await page.getByRole('button', { name: 'Việc cần làm', exact: true }).click()
  await check('cong-viec')

  expect(found).toEqual(
    Object.fromEntries(Object.keys(found).map((name) => [name, []])),
  )
})
