import { randomUUID } from 'node:crypto'
import axe from 'axe-core'
import { test, expect, type Page, type TestInfo } from '@playwright/test'
import { uploadMeeting, expectReady } from '../meeting.js'

async function register(
  page: Page,
  name: string,
  email: string,
  password: string,
) {
  await page.goto('/register')
  await page.getByLabel('Tên hiển thị', { exact: true }).fill(name)
  await page.getByRole('textbox', { name: 'Email', exact: true }).fill(email)
  await page.getByLabel('Mật khẩu', { exact: true }).fill(password)
  await page.getByLabel('Nhập lại mật khẩu', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Tạo tài khoản' }).click()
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
        .map((v) => ({ id: v.id, nodes: v.nodes.map((n) => n.target) })),
      overflow: document.documentElement.scrollWidth > innerWidth,
    }))
    expect(result.issues).toEqual([])
    expect(result.overflow).toBe(false)
  }
  await page.setViewportSize({ width: 1440, height: 900 })
}

test('FE-21/PRIV-18: hai tài khoản chia sẻ qua nhóm, nghe, xuất và thu hồi quyền', async ({
  browser,
}, info) => {
  const owner = await browser.newContext(),
    member = await browser.newContext()
  const lan = await owner.newPage(),
    minh = await member.newPage()
  const key = randomUUID()
  const password = 'E2e!' + randomUUID()
  const email = 'fe21-minh-' + key + '@example.com'
  let groupId = '',
    meetingId = ''
  try {
    await register(lan, 'Lan', 'fe21-lan-' + key + '@example.com', password)
    await register(minh, 'Minh', email, password)
    await lan.goto('/groups')
    await lan.getByLabel('Tên nhóm mới').fill('Nhóm E2E ' + key)
    const creation = lan.waitForResponse(
      (r) =>
        r.url().endsWith('/api/v1/groups') && r.request().method() === 'POST',
    )
    await lan.getByRole('button', { name: 'Tạo nhóm', exact: true }).click()
    const created = await creation
    expect(created.status()).toBe(201)
    groupId = (await created.json()).id
    await lan.getByRole('link', { name: new RegExp('Nhóm E2E ' + key) }).click()
    await lan.getByRole('heading', { name: 'Nhóm E2E ' + key }).waitFor()
    await accessible(lan, info, 'group')
    await lan.getByRole('button', { name: 'Thêm thành viên' }).click()
    await lan.getByLabel('Email đã đăng ký').fill(email)
    await lan.getByRole('button', { name: 'Thêm vào nhóm' }).click()
    await expect(lan.getByRole('alertdialog')).toHaveCount(0)
    await expect(lan.getByText(email, { exact: true })).toBeVisible()
    const createdMeeting = await uploadMeeting(lan, 'E2E nhóm ' + key, 30)
    meetingId = createdMeeting.meeting.id
    await expectReady(lan)
    await lan.getByRole('button', { name: 'Chia sẻ', exact: true }).click()
    await lan.getByLabel('Chọn nhóm').selectOption(groupId)
    await lan
      .getByRole('button', { name: 'Chia sẻ cuộc họp', exact: true })
      .click()
    await expect(
      lan.getByText('Đã chia sẻ cuộc họp.', { exact: true }),
    ).toBeVisible()
    await accessible(lan, info, 'share')
    await minh.goto('/meetings?scope=shared')
    await expect(minh.getByRole('link', { name: 'Cuộc họp mới' })).toHaveCount(
      0,
    )
    await minh
      .getByRole('link', { name: new RegExp('E2E nhóm ' + key) })
      .click()
    await expect(minh.getByText('Được chia sẻ bởi Lan · Chỉ xem')).toBeVisible()
    await accessible(minh, info, 'viewer')
    for (const name of [
      /Đổi tên/,
      /Sửa đoạn/,
      /Xóa cuộc họp/,
      /^Chia sẻ$/,
      /Lịch sử/,
      /Tạo lại/,
    ])
      await expect(minh.getByRole('button', { name })).toHaveCount(0)
    await expect(
      minh.getByRole('checkbox', { name: 'Bản AI gốc' }),
    ).toHaveCount(0)
    const audio = minh.locator('.audio-region audio')
    await expect
      .poll(() => audio.evaluate((a: HTMLAudioElement) => a.duration))
      .toBeGreaterThan(29)
    await minh.getByRole('button', { name: 'Tắt âm thanh' }).click()
    await minh.getByRole('button', { name: 'Phát audio', exact: true }).click()
    await expect
      .poll(() => audio.evaluate((a: HTMLAudioElement) => a.currentTime))
      .toBeGreaterThan(0)
    await minh.getByRole('button', { name: 'Tạm dừng' }).click()
    await minh.getByRole('button', { name: 'Xuất biên bản' }).click()
    await expect(
      minh
        .getByLabel('Phiên bản xuất')
        .getByRole('option', { name: 'Bản AI gốc' }),
    ).toHaveCount(0)
    const download = minh.waitForEvent('download')
    await minh
      .getByRole('button', { name: 'Dữ liệu (.json)', exact: true })
      .click()
    expect((await download).suggestedFilename()).toMatch(/\.json$/)
    await lan.getByRole('button', { name: 'Thu hồi Nhóm E2E ' + key }).click()
    await expect(lan.getByText('Đã thu hồi quyền xem.')).toBeVisible()
    await expect(
      minh.getByRole('heading', { name: 'Không tìm thấy cuộc họp' }),
    ).toBeVisible({ timeout: 20000 })
    await expect(
      minh.getByRole('region', { name: 'Transcript', exact: true }),
    ).toHaveCount(0)
    await minh.reload()
    await expect(
      minh.getByRole('heading', { name: 'Không tìm thấy cuộc họp' }),
    ).toBeVisible()
    await minh.goto('/meetings?scope=shared')
    await expect(
      minh.getByRole('link', { name: new RegExp('E2E nhóm ' + key) }),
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
