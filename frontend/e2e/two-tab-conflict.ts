import axe from 'axe-core'
import { randomUUID } from 'node:crypto'
import { writeFile } from 'node:fs/promises'
import {
  expect,
  type Browser,
  type BrowserContext,
  type Page,
  type TestInfo,
} from '@playwright/test'
import { createSyntheticUser } from './backend-fixtures.js'
import { uploadMeeting, expectReady } from './meeting.js'

export async function twoTabConflict(
  browser: Browser,
  first: Page,
  info: TestInfo,
  kind: 'task' | 'summary',
) {
  const owner = await createSyntheticUser(randomUUID())
  let secondContext: BrowserContext | undefined, meetingId: string | undefined
  const result = {
    kind,
    twoContexts: false,
    originalVersion: 0,
    firstSavedVersion: 0,
    finalVersion: 0,
    conflictStatus: 0,
    secondRequestVersions: [] as number[],
    sawNewerContent: false,
    keptDraft: false,
    persistedAfterReload: false,
    focusEntered: false,
    focusReturned: false,
    cancelledReloadKeptDraft: false,
    axeStates: [] as { width: number; violations: string[] }[],
    cleanedMeeting: false,
    cleanedUser: false,
    secondContextClosed: false,
    retries: info.retry,
    syntheticOnly: true,
    apiInterception: false,
    pageErrors: [] as string[],
  }
  const firstText = 'Nội dung tổng hợp được lưu từ tab một'
  const secondText = 'Bản nháp tổng hợp của tab hai được giữ qua xung đột'
  async function login(page: Page) {
    expect(
      (
        await page.request.post('/api/v1/auth/login', {
          data: {
            email: owner.email,
            password: process.env.SEED_DEMO_PASSWORD!,
          },
        })
      ).status(),
    ).toBe(200)
  }
  try {
    await login(first)
    const created = await uploadMeeting(first, `E2E two-tab ${kind}`, 30)
    meetingId = created.meeting.id
    await expectReady(first)
    const base = `/api/v1/meetings/${meetingId}`
    const initial =
      kind === 'task'
        ? (await (await first.request.get(`${base}/action-items`)).json())
            .items[0]
        : await (await first.request.get(`${base}/summary`)).json()
    result.originalVersion = initial.version
    expect(initial.version).toBe(1)
    const endpoint =
      kind === 'task' ? `${base}/action-items/${initial.id}` : `${base}/summary`
    const method = kind === 'task' ? 'PATCH' : 'PUT'
    const saveName = kind === 'task' ? 'Lưu công việc' : 'Lưu'
    const fieldName = kind === 'task' ? 'Sửa nội dung' : 'Chỉnh sửa tổng quan'
    secondContext = await browser.newContext({
      baseURL: String(info.project.use.baseURL),
      serviceWorkers: 'block',
    })
    const second = await secondContext.newPage()
    result.twoContexts = second.context() !== first.context()
    expect(result.twoContexts).toBe(true)
    for (const page of [first, second])
      page.on('pageerror', (error) => result.pageErrors.push(error.name))
    await login(second)
    await second.goto(`/meetings/${meetingId}`)
    await expectReady(second)
    for (const page of [first, second]) {
      if (kind === 'task')
        await page
          .locator('.notes-tabs')
          .getByRole('button', { name: /^Công việc/ })
          .click()
      await page
        .getByRole('button', {
          name: kind === 'task' ? `Sửa công việc ${initial.id}` : 'Chỉnh sửa',
          exact: true,
        })
        .click()
    }
    await second
      .getByRole('textbox', { name: fieldName, exact: true })
      .fill(secondText)
    await first
      .getByRole('textbox', { name: fieldName, exact: true })
      .fill(firstText)
    const firstSave = first.waitForResponse(
      (r) => r.request().method() === method && r.url().endsWith(endpoint),
    )
    await first.getByRole('button', { name: saveName, exact: true }).click()
    const firstResponse = await firstSave
    expect(firstResponse.status()).toBe(200)
    result.firstSavedVersion = (await firstResponse.json()).version
    expect(result.firstSavedVersion).toBe(2)
    const conflictResponse = second.waitForResponse(
      (r) => r.request().method() === method && r.url().endsWith(endpoint),
    )
    await second.getByRole('button', { name: saveName, exact: true }).click()
    const refused = await conflictResponse
    result.conflictStatus = refused.status()
    result.secondRequestVersions.push(refused.request().postDataJSON().version)
    expect(refused.status()).toBe(409)
    expect((await refused.json()).error.code).toBe('VERSION_CONFLICT')
    const dialog = second.getByRole('alertdialog')
    await expect(dialog).toBeVisible()
    await expect(
      second.getByRole('textbox', { name: fieldName, exact: true }),
    ).toHaveValue(secondText)
    result.keptDraft = true
    await expect(dialog.getByRole('button').first()).toBeFocused()
    result.focusEntered = true
    async function scanConflict() {
      await second.addScriptTag({ content: axe.source })
      await second.evaluate(() => document.fonts.ready.then(() => undefined))
      const violations = await second.evaluate(async () =>
        (
          await (window as typeof window & { axe: typeof axe }).axe.run(
            document,
          )
        ).violations.map((item) => item.id),
      )
      result.axeStates.push({
        width: second.viewportSize()?.width ?? 0,
        violations,
      })
      expect(violations).toEqual([])
      if (process.env.E2E_CAPTURE_CONFLICTS === '1')
        await second.screenshot({
          path: info.outputPath(
            `two-tab-${kind}-${second.viewportSize()?.width}.png`,
          ),
        })
    }
    await scanConflict()
    const leavePrompt = second.waitForEvent('dialog')
    const blockedReload = second.reload({ timeout: 10_000 }).catch(() => null)
    const prompt = await leavePrompt
    expect(prompt.type()).toBe('beforeunload')
    await prompt.dismiss()
    await blockedReload
    await expect(dialog).toBeVisible()
    await expect(
      second.getByRole('textbox', { name: fieldName, exact: true }),
    ).toHaveValue(secondText)
    result.cancelledReloadKeptDraft = true
    await dialog.getByRole('button', { name: 'Để sau', exact: true }).click()
    await expect(
      second.getByRole('button', { name: saveName, exact: true }),
    ).toBeFocused()
    result.focusReturned = true
    await second.setViewportSize({ width: 375, height: 812 })
    await second
      .getByRole('navigation', { name: 'Nội dung cuộc họp' })
      .getByRole('button', {
        name: kind === 'task' ? 'Việc cần làm' : 'Tóm tắt',
        exact: true,
      })
      .click()
    const reopen = second.waitForResponse(
      (r) => r.request().method() === method && r.url().endsWith(endpoint),
    )
    await second.getByRole('button', { name: saveName, exact: true }).click()
    const refusedAgain = await reopen
    expect(refusedAgain.status()).toBe(409)
    result.secondRequestVersions.push(
      refusedAgain.request().postDataJSON().version,
    )
    await expect(dialog).toBeVisible()
    await expect(dialog.getByRole('button').first()).toBeFocused()
    await scanConflict()
    await dialog
      .getByRole('button', {
        name: kind === 'task' ? 'Tải lại danh sách công việc' : 'Xem bản mới',
        exact: true,
      })
      .click()
    const comparison = second.getByRole('region', {
      name: kind === 'task' ? 'Bản công việc hiện tại' : 'Bản tóm tắt hiện tại',
      exact: true,
    })
    await expect(comparison.getByText(firstText, { exact: true })).toBeVisible()
    result.sawNewerContent = true
    if (process.env.E2E_CAPTURE_CONFLICTS === '1') {
      await comparison.scrollIntoViewIfNeeded()
      await second.screenshot({
        path: info.outputPath(`two-tab-${kind}-comparison-375.png`),
      })
    }
    await comparison
      .getByRole('button', { name: 'Tiếp tục với bản nháp', exact: true })
      .click()
    const secondSave = second.waitForResponse(
      (r) => r.request().method() === method && r.url().endsWith(endpoint),
    )
    await second.getByRole('button', { name: saveName, exact: true }).click()
    const saved = await secondSave
    result.secondRequestVersions.push(saved.request().postDataJSON().version)
    expect(saved.status()).toBe(200)
    const stored = await saved.json()
    result.finalVersion = stored.version
    expect(stored.version).toBe(3)
    expect(kind === 'task' ? stored.description : stored.content.overview).toBe(
      secondText,
    )
    await expect(second.getByText(secondText, { exact: true })).toBeVisible()
    await second.reload()
    if ((second.viewportSize()?.width ?? 1280) < 760)
      await second
        .getByRole('navigation', { name: 'Nội dung cuộc họp' })
        .getByRole('button', {
          name: kind === 'task' ? 'Việc cần làm' : 'Tóm tắt',
          exact: true,
        })
        .click()
    else if (kind === 'task')
      await second
        .locator('.notes-tabs')
        .getByRole('button', { name: /^Công việc/ })
        .click()
    await expect(second.getByText(secondText, { exact: true })).toBeVisible()
    const persisted =
      kind === 'task'
        ? (
            await (await second.request.get(`${base}/action-items`)).json()
          ).items.find((item: { id: string }) => item.id === initial.id)
        : await (await second.request.get(endpoint)).json()
    expect(persisted.version).toBe(3)
    expect(
      kind === 'task' ? persisted.description : persisted.content.overview,
    ).toBe(secondText)
    result.persistedAfterReload = true
    expect(result.pageErrors).toEqual([])
  } finally {
    try {
      if (secondContext) {
        await secondContext.close()
        result.secondContextClosed = true
      }
      if (meetingId) {
        expect(
          (
            await first.request.delete(`/api/v1/meetings/${meetingId}`)
          ).status(),
        ).toBe(204)
        result.cleanedMeeting = true
      }
    } finally {
      expect((await first.request.delete('/api/v1/auth/me')).status()).toBe(204)
      result.cleanedUser = true
      await writeFile(
        info.outputPath(`two-tab-${kind}-result.json`),
        JSON.stringify(result, null, 2) + '\n',
        'utf8',
      )
    }
  }
}
