import axe from 'axe-core'
import { randomUUID } from 'node:crypto'
import { writeFile } from 'node:fs/promises'
import { expect, test, type BrowserContext } from '@playwright/test'
import { createSyntheticUser } from '../backend-fixtures.js'
import { uploadMeeting, expectReady } from '../meeting.js'

test('FE-13/16: resolving a stale task description preserves the speaker assignment from the other tab', async ({
  browser,
  page,
}, info) => {
  const owner = await createSyntheticUser(randomUUID())
  let context: BrowserContext | undefined, meetingId: string | undefined
  const result = {
    twoContexts: false,
    conflictStatus: 0,
    savedVersion: 0,
    speakerPreserved: false,
    afterReload: false,
    cleanedMeeting: false,
    cleanedUser: false,
    secondContextClosed: false,
    apiInterception: false,
    syntheticOnly: true,
    retries: info.retry,
    axe: [] as { width: number; violations: string[] }[],
  }
  try {
    const login = async (request: typeof page.request) =>
      expect(
        (
          await request.post('/api/v1/auth/login', {
            data: {
              email: owner.email,
              password: process.env.SEED_DEMO_PASSWORD!,
            },
          })
        ).status(),
      ).toBe(200)
    await login(page.request)
    const created = await uploadMeeting(page, 'E2E phân công qua hai tab', 30)
    meetingId = created.meeting.id
    await expectReady(page)
    const base = `/api/v1/meetings/${meetingId}`
    const transcript = await (
      await page.request.get(`${base}/transcript`)
    ).json()
    const speaker = transcript.speakers[0]
    const createdTask = await page.request.post(`${base}/action-items`, {
      data: {
        description: 'Công việc tổng hợp chưa giao',
        assignee_name: null,
        assignee_speaker_id: null,
        due_date: null,
        status: 'open',
      },
    })
    expect(createdTask.status()).toBe(201)
    const task = await createdTask.json()
    expect(task.version).toBe(1)
    context = await browser.newContext({
      baseURL: String(info.project.use.baseURL),
      serviceWorkers: 'block',
    })
    const second = await context.newPage()
    result.twoContexts = second.context() !== page.context()
    expect(result.twoContexts).toBe(true)
    await login(second.request)
    await second.goto(`/meetings/${meetingId}`)
    await second
      .locator('.notes-tabs')
      .getByRole('button', { name: /^Công việc/ })
      .click()
    await second
      .getByRole('button', { name: `Sửa công việc ${task.id}`, exact: true })
      .click()
    await second
      .getByRole('textbox', { name: 'Sửa nội dung', exact: true })
      .fill('Nội dung nháp vẫn giữ người phụ trách mới')
    const assigned = await page.request.patch(
      `${base}/action-items/${task.id}`,
      {
        data: {
          assignee_name: null,
          assignee_speaker_id: speaker.id,
          version: 1,
        },
      },
    )
    expect(assigned.status()).toBe(200)
    expect((await assigned.json()).version).toBe(2)
    const refusal = second.waitForResponse(
      (response) =>
        response.request().method() === 'PATCH' &&
        response.url().endsWith(`/action-items/${task.id}`),
    )
    await second
      .getByRole('button', { name: 'Lưu công việc', exact: true })
      .click()
    result.conflictStatus = (await refusal).status()
    expect(result.conflictStatus).toBe(409)
    await second
      .getByRole('alertdialog')
      .getByRole('button', { name: 'Tải lại danh sách công việc', exact: true })
      .click()
    const comparison = second.getByRole('region', {
      name: 'Bản công việc hiện tại',
      exact: true,
    })
    await expect(comparison.getByRole('definition').first()).toHaveText(
      speaker.display_name,
    )
    await expect(
      second.getByRole('textbox', { name: 'Sửa nội dung', exact: true }),
    ).toHaveValue('Nội dung nháp vẫn giữ người phụ trách mới')
    for (const width of [1280, 375]) {
      await second.setViewportSize({ width, height: width === 375 ? 812 : 900 })
      if (width === 375)
        await second
          .getByRole('navigation', { name: 'Nội dung cuộc họp' })
          .getByRole('button', { name: 'Việc cần làm', exact: true })
          .click()
      await comparison
        .getByRole('heading', { name: 'Đối chiếu trước khi tiếp tục' })
        .scrollIntoViewIfNeeded()
      await second.addScriptTag({ content: axe.source })
      const violations = await second.evaluate(async () =>
        (
          await (window as typeof window & { axe: typeof axe }).axe.run(
            document,
          )
        ).violations.map((item) => item.id),
      )
      result.axe.push({ width, violations })
      expect(violations).toEqual([])
      await second.screenshot({
        path: info.outputPath(`task-assignee-${width}.png`),
      })
    }
    await comparison
      .getByRole('button', { name: 'Tiếp tục với bản nháp', exact: true })
      .click()
    await expect(
      second.getByRole('combobox', { name: 'Sửa người nói', exact: true }),
    ).toHaveValue(speaker.id)
    const saving = second.waitForResponse(
      (response) =>
        response.request().method() === 'PATCH' &&
        response.url().endsWith(`/action-items/${task.id}`),
    )
    await second
      .getByRole('button', { name: 'Lưu công việc', exact: true })
      .click()
    const saved = await saving
    expect(saved.status()).toBe(200)
    expect(saved.request().postDataJSON()).toMatchObject({
      version: 2,
      assignee_name: null,
      assignee_speaker_id: speaker.id,
    })
    result.savedVersion = (await saved.json()).version
    expect(result.savedVersion).toBe(3)
    await expect(
      second.getByText('Nội dung nháp vẫn giữ người phụ trách mới', {
        exact: true,
      }),
    ).toBeVisible()
    await second.reload()
    await second
      .getByRole('navigation', { name: 'Nội dung cuộc họp' })
      .getByRole('button', { name: 'Việc cần làm', exact: true })
      .click()
    const row = second.locator('.task').filter({
      has: second.getByText('Nội dung nháp vẫn giữ người phụ trách mới', {
        exact: true,
      }),
    })
    await expect(row.locator('.task-meta')).toContainText(speaker.display_name)
    const persisted = (
      await (await second.request.get(`${base}/action-items`)).json()
    ).items.find((item: { id: string }) => item.id === task.id)
    expect(persisted).toMatchObject({
      version: 3,
      assignee_speaker_id: speaker.id,
      assignee_name: null,
    })
    result.speakerPreserved = true
    result.afterReload = true
  } finally {
    if (context) {
      await context.close()
      result.secondContextClosed = true
    }
    if (meetingId) {
      expect(
        (await page.request.delete(`/api/v1/meetings/${meetingId}`)).status(),
      ).toBe(204)
      result.cleanedMeeting = true
    }
    expect((await page.request.delete('/api/v1/auth/me')).status()).toBe(204)
    result.cleanedUser = true
    await writeFile(
      info.outputPath('task-assignee-result.json'),
      JSON.stringify(result, null, 2) + '\n',
      'utf8',
    )
  }
})
