import { test, expect, login } from '../fixtures.js'
import type { Locator, Page } from '@playwright/test'

test.use({
  signedIn: undefined,
  viewport: { width: 390, height: 844 },
  hasTouch: true,
  isMobile: true,
})

async function expectNoHorizontalScroll(page: Page) {
  const { innerWidth, scrollWidth } = await page.evaluate(() => ({
    innerWidth: window.innerWidth,
    scrollWidth: document.documentElement.scrollWidth,
  }))
  expect(scrollWidth).toBeLessThanOrEqual(innerWidth)
}

// Dung sai subpixel float32 của Chromium khi tính boundingBox/getBoundingClientRect (ví dụ 44 - 2^-18 ≈ 43.999996).
const SUBPIXEL_EPSILON = 0.05

async function expectTapReady(locator: Locator, minHeight = 44) {
  await expect(locator).toBeVisible()
  const box = await locator.boundingBox()
  expect(box).not.toBeNull()
  expect(box!.height).toBeGreaterThanOrEqual(minHeight - SUBPIXEL_EPSILON)
  expect(box!.x).toBeGreaterThanOrEqual(0)
  expect(box!.x + box!.width).toBeLessThanOrEqual(390.5)
}

async function expectTidyTopbar(page: Page) {
  const layout = await page.evaluate(() => {
    const brand = document
      .querySelector('.topbar .brand')
      ?.getBoundingClientRect()
    const profile = document
      .querySelector('.topbar .top-right .settings-link')
      ?.getBoundingClientRect()
    const navItems = [
      ...document.querySelectorAll('.topbar nav .nav-item'),
    ].map((item) => {
      const rect = item.getBoundingClientRect()
      return {
        left: rect.left,
        right: rect.right,
        top: rect.top,
        bottom: rect.bottom,
        height: rect.height,
      }
    })
    return {
      brand: brand ? { top: brand.top, right: brand.right } : null,
      profile: profile
        ? {
            top: profile.top,
            left: profile.left,
            right: profile.right,
            height: profile.height,
          }
        : null,
      navItems,
    }
  })

  expect(layout.brand).not.toBeNull()
  expect(layout.profile).not.toBeNull()
  // Thương hiệu và ảnh đại diện nằm gọn cùng hàng đầu, không chồng lên nhau.
  expect(Math.abs(layout.brand!.top - layout.profile!.top)).toBeLessThan(20)
  expect(layout.profile!.left).toBeGreaterThan(layout.brand!.right)
  expect(layout.profile!.right).toBeLessThanOrEqual(390.5)
  expect(layout.profile!.height).toBeGreaterThanOrEqual(44 - SUBPIXEL_EPSILON)

  // Ba mục điều hướng nằm tách bạch, không chồng lên nhau và đủ vùng bấm.
  expect(layout.navItems).toHaveLength(3)
  for (let i = 0; i < layout.navItems.length; i++) {
    const item = layout.navItems[i]
    expect(item.top).toBeGreaterThan(700)
    expect(item.height).toBeGreaterThanOrEqual(44 - SUBPIXEL_EPSILON)
    expect(item.right).toBeLessThanOrEqual(390.5)
    if (i > 0) {
      const prev = layout.navItems[i - 1]
      expect(Math.abs(item.top - prev.top)).toBeLessThan(4)
      expect(item.left).toBeGreaterThanOrEqual(prev.right - 0.1)
    }
  }
}

test('FE-23: các trang hoạt động ổn định ở cỡ điện thoại 390x844', async ({
  page,
}) => {
  // 1. Lần mở đầu tiên chưa đăng nhập: về /login và không báo hết phiên.
  await page.goto('/meetings')
  await expect(
    page.getByRole('heading', { name: 'Chào mừng trở lại' }),
  ).toBeVisible()
  await expect(page.getByText(/Phiên đăng nhập đã hết hạn/)).toHaveCount(0)
  await expectNoHorizontalScroll(page)
  await expectTapReady(page.getByRole('button', { name: 'Đăng nhập' }))

  // 2. Danh sách cuộc họp.
  await login(page)
  await expect(
    page.getByRole('heading', { name: 'Cuộc họp', exact: true }),
  ).toBeVisible()
  await expectNoHorizontalScroll(page)
  await expectTidyTopbar(page)
  await expectTapReady(page.getByRole('link', { name: 'Cuộc họp mới' }))
  await expectTapReady(page.getByRole('button', { name: 'Được chia sẻ' }))

  // 3. Tạo cuộc họp mới và ghi âm.
  await page.getByRole('link', { name: 'Cuộc họp mới' }).click()
  await expect(
    page.locator('.phone-header').getByText('Cuộc họp mới'),
  ).toBeVisible()
  await expectNoHorizontalScroll(page)
  await expectTapReady(page.locator('.phone-header a'))
  await expectTapReady(page.getByRole('button', { name: 'Tải tệp lên' }))
  await expect(
    page.getByRole('button', { name: 'Bắt đầu ghi âm' }),
  ).toBeDisabled()
  await page
    .getByRole('checkbox', { name: /Tôi xác nhận đã có sự đồng ý/ })
    .check()
  const startRecord = page.getByRole('button', { name: 'Bắt đầu ghi âm' })
  await expectTapReady(startRecord)
  await startRecord.click()
  const stopRecord = page.getByRole('button', { name: 'Dừng ghi âm' })
  await expect(stopRecord).toBeVisible()
  await page.waitForTimeout(800)
  await stopRecord.click()
  const reRecord = page.getByRole('button', { name: 'Ghi lại' })
  await expectTapReady(reRecord)
  await expect(
    page.getByText('Xác nhận sự đồng ý rồi bấm bắt đầu.'),
  ).toHaveCount(0)
  await expect(page.getByRole('textbox', { name: 'Tên cuộc họp' })).toHaveValue(
    /^Bản ghi \d{2}-\d{2}-\d{4} \d{2}\.\d{2}$/,
  )
  await expectTapReady(page.getByRole('button', { name: 'Tạo biên bản' }))
  await expectNoHorizontalScroll(page)

  // 4. Chi tiết cuộc họp, transcript và công việc.
  const { items } = await (await page.request.get('/api/v1/meetings')).json()
  await page.goto(`/meetings/${items[0].id}`)
  const backLink = page.locator('.phone-header a').first()
  await page.getByRole('button', { name: 'Tùy chọn cuộc họp' }).click()
  const shareButton = page.getByRole('button', { name: 'Chia sẻ' })
  const exportButton = page.getByRole('button', { name: 'Xuất biên bản' })
  await expectTapReady(backLink)
  await expectTapReady(shareButton)
  await expectTapReady(exportButton)
  await expectNoHorizontalScroll(page)

  // Nút quay lại "Cuộc họp" không chạm hoặc chồng nút "Chia sẻ".
  const backBox = (await backLink.boundingBox())!
  const shareBox = (await shareButton.boundingBox())!
  const separatedVertically = shareBox.y >= backBox.y + backBox.height
  const separatedHorizontally = shareBox.x >= backBox.x + backBox.width + 12
  expect(separatedVertically || separatedHorizontally).toBe(true)

  // Các nút chính bấm được và mở gọn trong màn hình.
  await shareButton.click()
  await expect(
    page.getByRole('alertdialog', { name: 'Chia sẻ cuộc họp' }),
  ).toBeVisible()
  await expectNoHorizontalScroll(page)
  await page.getByRole('button', { name: 'Đóng' }).click()

  await exportButton.click()
  const exportMenu = page.locator('.export-menu')
  await expect(exportMenu).toBeVisible()
  const menuBox = (await exportMenu.boundingBox())!
  expect(menuBox.x).toBeGreaterThanOrEqual(0)
  expect(menuBox.x + menuBox.width).toBeLessThanOrEqual(390.5)
  await exportButton.click()

  // Ô chọn người nói đủ rộng để không cắt "Chưa xác định" và giữ chữ >= 16px.
  await page.getByRole('button', { name: 'Bản chép', exact: true }).click()
  const speakerSelect = page.locator('.segment-actions select').first()
  await expect(speakerSelect).toBeVisible()
  const selectMetrics = await speakerSelect.evaluate((el) => {
    const rect = el.getBoundingClientRect()
    return {
      width: rect.width,
      height: rect.height,
      right: rect.right,
      fontSize: parseFloat(getComputedStyle(el).fontSize),
    }
  })
  expect(selectMetrics.fontSize).toBeGreaterThanOrEqual(16)
  expect(selectMetrics.width).toBeGreaterThanOrEqual(150)
  expect(selectMetrics.height).toBeGreaterThanOrEqual(44 - SUBPIXEL_EPSILON)
  expect(selectMetrics.right).toBeLessThanOrEqual(390.5)

  // Tab Công việc không tràn ngang và nút chính bấm được.
  await page.getByRole('button', { name: 'Việc cần làm', exact: true }).click()
  await expectTapReady(page.getByRole('button', { name: 'Thêm công việc' }), 40)
  await expectNoHorizontalScroll(page)

  // 5. Nhóm và chi tiết nhóm.
  await page.goto('/groups')
  await expect(
    page.getByRole('heading', { name: 'Nhóm', exact: true }),
  ).toBeVisible()
  await expectNoHorizontalScroll(page)
  await expectTidyTopbar(page)
  const createGroup = page.getByRole('button', { name: 'Tạo nhóm mới' })
  await expectTapReady(createGroup)
  await createGroup.click()
  await expectTapReady(
    page.getByRole('button', { name: 'Tạo nhóm', exact: true }),
  )
  const firstGroup = page.locator('.group-directory a.resource-row').first()
  if (await firstGroup.count()) {
    await firstGroup.click()
    await expect(
      page.getByRole('heading', { name: 'Thành viên', exact: true }),
    ).toBeVisible()
    await expectNoHorizontalScroll(page)
    await expectTapReady(page.getByRole('button', { name: 'Rời nhóm' }))
  }

  // 6. Chat: danh sách hội thoại và khung chat.
  await page.goto('/messages')
  await expect(
    page.getByRole('heading', { name: 'Tin nhắn', exact: true }),
  ).toBeVisible()
  await expectNoHorizontalScroll(page)
  await expectTidyTopbar(page)
  const newChatButton = page.getByRole('button', { name: 'Tin nhắn mới' })
  await expectTapReady(newChatButton)
  await newChatButton.click()
  await expect(
    page.getByRole('alertdialog', { name: 'Tin nhắn mới' }),
  ).toBeVisible()
  await page.getByRole('button', { name: 'Hủy' }).click()

  const firstConversation = page.locator('.conversation-row').first()
  if (await firstConversation.count()) {
    await firstConversation.click()
    await expect(page.getByLabel('Nội dung tin nhắn')).toBeVisible()
    await expectNoHorizontalScroll(page)
    await expectTapReady(page.getByRole('link', { name: 'Tất cả hội thoại' }))
    await expectTapReady(
      page.getByRole('button', { name: 'Gửi tin', exact: true }),
    )
    await expectTapReady(
      page.getByRole('button', { name: 'Đính kèm cuộc họp', exact: true }),
    )
  }

  // 7. Cài đặt.
  await page.goto('/settings')
  await expect(
    page.getByRole('heading', { name: 'Cài đặt', exact: true }),
  ).toBeVisible()
  await expectNoHorizontalScroll(page)
  await expectTapReady(page.getByRole('switch', { name: 'Chế độ tối' }))
  await expectTapReady(page.getByRole('switch', { name: 'Thông báo' }))
  await expectTapReady(page.getByRole('button', { name: 'Đăng xuất' }))
  await expectTapReady(page.getByRole('button', { name: 'Xóa tài khoản' }))
})
