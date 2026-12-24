import { randomUUID } from 'node:crypto'
import axe from 'axe-core'
import {
  test,
  expect,
  type Page,
  type Locator,
  type TestInfo,
} from '@playwright/test'
import { syntheticWav } from '../audio.js'
import { expectReady } from '../meeting.js'
async function tabTo(page: Page, target: Locator) {
  await expect(target).toBeVisible()
  for (let i = 0; i < 90; i++) {
    if (
      await target.evaluate((element) => element === document.activeElement)
    ) {
      await expect(target).toBeFocused()
      const style = await target.evaluate((element) => {
        const s = getComputedStyle(element)
        return { width: parseFloat(s.outlineWidth), style: s.outlineStyle }
      })
      expect(style.width).toBeGreaterThanOrEqual(2)
      expect(style.style).not.toBe('none')
      return
    }
    await page.keyboard.press('Tab')
  }
  throw new Error('Không tới được điều khiển chat bằng Tab trong 90 bước.')
}
async function activate(page: Page, target: Locator) {
  await tabTo(page, target)
  await page.keyboard.press('Enter')
}
async function type(page: Page, target: Locator, text: string) {
  await tabTo(page, target)
  await page.keyboard.press('ControlOrMeta+A')
  await page.keyboard.insertText(text)
}
async function register(
  page: Page,
  name: string,
  email: string,
  password: string,
) {
  await page.goto('/register')
  await type(page, page.getByLabel('Tên hiển thị', { exact: true }), name)
  await type(
    page,
    page.getByRole('textbox', { name: 'Email', exact: true }),
    email,
  )
  await type(page, page.getByLabel('Mật khẩu', { exact: true }), password)
  await type(
    page,
    page.getByLabel('Nhập lại mật khẩu', { exact: true }),
    password,
  )
  await activate(
    page,
    page.getByRole('button', { name: 'Tạo tài khoản', exact: true }),
  )
  await expect(page).toHaveURL(/\/meetings$/)
}
async function accessible(page: Page, info: TestInfo, name: string) {
  for (const width of [1440, 375]) {
    await page.setViewportSize({ width, height: 900 })
    await page.evaluate(() => document.fonts.ready)
    await page.screenshot({
      path: info.outputPath(`${name}-${width}.png`),
      fullPage: true,
    })
    await page.addScriptTag({ content: axe.source })
    const result = await page.evaluate(async () => ({
      issues: (await axe.run(document)).violations
        .filter((v) => v.impact === 'serious' || v.impact === 'critical')
        .map((v) => ({ id: v.id, targets: v.nodes.map((n) => n.target) })),
      overflow: document.documentElement.scrollWidth > innerWidth,
    }))
    expect(result.issues).toEqual([])
    expect(result.overflow).toBe(false)
  }
  await page.setViewportSize({ width: 1440, height: 900 })
}
test('FE-22/PRIV-19: hai tài khoản chat bằng bàn phím, mở thẻ rồi thu hồi quyền', async ({
  browser,
}, info) => {
  test.setTimeout(180_000)
  const owner = await browser.newContext(),
    member = await browser.newContext(),
    lan = await owner.newPage(),
    minh = await member.newPage(),
    key = randomUUID(),
    password = 'E2e!' + randomUUID(),
    email = 'fe22-minh-' + key + '@example.com'
  let groupId = '',
    meetingId = ''
  try {
    await register(lan, 'Lan', 'fe22-lan-' + key + '@example.com', password)
    await register(minh, 'Minh', email, password)
    await activate(lan, lan.getByRole('link', { name: 'Nhóm', exact: true }))
    await type(lan, lan.getByLabel('Tên nhóm mới'), 'Nhóm chat ' + key)
    const create = lan.waitForResponse(
      (r) =>
        r.url().endsWith('/api/v1/groups') && r.request().method() === 'POST',
    )
    await activate(
      lan,
      lan.getByRole('button', { name: 'Tạo nhóm', exact: true }),
    )
    const group = await create
    expect(group.status()).toBe(201)
    groupId = (await group.json()).id
    await activate(
      lan,
      lan.getByRole('link', { name: new RegExp('Nhóm chat ' + key) }),
    )
    await activate(lan, lan.getByRole('button', { name: 'Thêm thành viên' }))
    await type(lan, lan.getByLabel('Email đã đăng ký'), email)
    await activate(lan, lan.getByRole('button', { name: 'Thêm vào nhóm' }))
    await expect(lan.getByRole('alertdialog')).toHaveCount(0)
    await activate(lan, lan.getByRole('button', { name: 'Mở hội thoại nhóm' }))
    await expect(
      lan.getByRole('heading', { name: 'Nhóm chat ' + key }),
    ).toBeVisible()
    // Thiết lập cuộc họp bằng bàn phím; API filechooser thay thao tác hộp thoại OS.
    await activate(
      lan,
      lan.getByRole('link', { name: 'Cuộc họp', exact: true }),
    )
    await activate(
      lan,
      lan.getByRole('link', { name: 'Cuộc họp mới', exact: true }),
    )
    const chooser = lan.waitForEvent('filechooser')
    await activate(lan, lan.getByRole('button', { name: 'Chọn file trên máy' }))
    await (await chooser).setFiles(syntheticWav(30))
    await type(
      lan,
      lan.getByRole('textbox', { name: 'Tên cuộc họp' }),
      'Họp chat ' + key,
    )
    await tabTo(
      lan,
      lan.getByRole('checkbox', { name: /Tôi xác nhận đã có sự đồng ý/ }),
    )
    await lan.keyboard.press('Space')
    const upload = lan.waitForResponse(
      (r) =>
        r.url().endsWith('/api/v1/meetings') && r.request().method() === 'POST',
    )
    await activate(
      lan,
      lan.getByRole('button', { name: 'Tạo biên bản', exact: true }),
    )
    const created = await upload
    expect(created.status()).toBe(201)
    meetingId = (await created.json()).meeting.id
    await expectReady(lan)
    await activate(
      lan,
      lan.getByRole('button', { name: 'Chia sẻ', exact: true }),
    )
    await activate(lan, lan.getByRole('link', { name: 'Gửi vào tin nhắn' }))
    await activate(lan, lan.getByRole('button', { name: 'Tin nhắn mới' }))
    await type(lan, lan.getByLabel('Email người nhận'), email)
    await activate(lan, lan.getByRole('button', { name: 'Mở hội thoại' }))
    await expect(
      lan.getByRole('alertdialog', { name: 'Gửi cuộc họp' }),
    ).toBeVisible()
    await expect(
      lan.getByText(/Người nhận sẽ xem được biên bản và nghe được bản ghi/),
    ).toBeVisible()
    const radio = lan.getByRole('radio', {
      name: new RegExp('Họp chat ' + key),
    })
    await expect(radio).toBeChecked()
    await expect(
      lan.getByRole('button', { name: 'Gửi cuộc họp', exact: true }),
    ).toBeEnabled()
    await accessible(lan, info, 'meeting-picker')
    await activate(
      lan,
      lan.getByRole('button', { name: 'Gửi cuộc họp', exact: true }),
    )
    await expect(lan.getByRole('alertdialog')).toHaveCount(0)
    const card = lan
      .getByRole('log')
      .getByRole('link', { name: new RegExp('Họp chat ' + key) })
    await expect(card).toBeVisible()
    await activate(minh, minh.getByRole('link', { name: /^Tin nhắn/ }))
    await activate(minh, minh.getByRole('link', { name: /Lan/ }))
    await expect(
      minh
        .getByRole('log')
        .getByRole('link', { name: new RegExp('Họp chat ' + key) }),
    ).toBeVisible({ timeout: 20000 })
    await activate(
      minh,
      minh
        .getByRole('log')
        .getByRole('link', { name: new RegExp('Họp chat ' + key) }),
    )
    await expect(minh.getByText('Được chia sẻ bởi Lan · Chỉ xem')).toBeVisible()
    await expect(
      minh.getByRole('button', { name: 'Đổi tên cuộc họp' }),
    ).toHaveCount(0)
    await activate(
      minh,
      minh.getByRole('link', { name: 'Cuộc họp', exact: true }),
    )
    await activate(minh, minh.getByRole('link', { name: /^Tin nhắn/ }))
    await activate(minh, minh.getByRole('link', { name: /Lan/ }))
    const input = lan.getByRole('textbox', { name: 'Nội dung tin nhắn' })
    await type(lan, input, 'Mình gửi biên bản tổng hợp.')
    await lan.keyboard.press('Enter')
    await expect(
      lan
        .getByRole('log')
        .getByText('Mình gửi biên bản tổng hợp.', { exact: true }),
    ).toHaveCount(1)
    await expect(
      minh
        .getByRole('log')
        .getByText('Mình gửi biên bản tổng hợp.', { exact: true }),
    ).toBeVisible({ timeout: 15000 })
    await type(
      minh,
      minh.getByRole('textbox', { name: 'Nội dung tin nhắn' }),
      'Đã nhận',
    )
    await minh.keyboard.press('Shift+Enter')
    await minh.keyboard.insertText('Hẹn 9 giờ')
    await minh.keyboard.press('Enter')
    await expect(
      lan.getByRole('log').getByText('Đã nhận\nHẹn 9 giờ', { exact: true }),
    ).toHaveCount(1, { timeout: 15000 })
    await accessible(lan, info, 'chat-owner')
    await accessible(minh, info, 'chat-recipient')
    // Tin cũ đang giữ trong khung cũng phải mất tiêu đề/link sau thu hồi.
    await activate(lan, card)
    await activate(
      lan,
      lan.getByRole('button', { name: 'Chia sẻ', exact: true }),
    )
    await activate(
      lan,
      lan.getByRole('button', { name: 'Thu hồi Minh', exact: true }),
    )
    await expect(lan.getByText('Đã thu hồi quyền xem.')).toBeVisible()
    await expect(
      minh
        .getByRole('log')
        .getByText('Không còn được chia sẻ', { exact: true }),
    ).toBeVisible({ timeout: 15000 })
    await expect(
      minh
        .getByRole('log')
        .getByRole('link', { name: new RegExp('Họp chat ' + key) }),
    ).toHaveCount(0)
    await expect(
      minh.getByRole('log').getByText('Họp chat ' + key, { exact: true }),
    ).toHaveCount(0)
  } finally {
    if (meetingId) await lan.request.delete('/api/v1/meetings/' + meetingId)
    if (groupId) await lan.request.delete('/api/v1/groups/' + groupId)
    await lan.request.delete('/api/v1/auth/me')
    await minh.request.delete('/api/v1/auth/me')
    await owner.close()
    await member.close()
  }
})
