import { randomUUID } from 'node:crypto'
import { writeFile } from 'node:fs/promises'
import axe from 'axe-core'
import { test, expect } from '@playwright/test'
import { createSyntheticUser } from '../backend-fixtures.js'
import { uploadMeeting, expectReady } from '../meeting.js'
import jobFixture from '../../../contracts/fixtures/api/job_retry_scheduled.json' with { type: 'json' }

test('FE-16: Chromium axe checks the following-job, refused-edit and replaced-transcript states', async ({
  page,
}, info) => {
  const owner = await createSyntheticUser(randomUUID())
  let id: string | undefined
  const result = {
    responseInterception: true,
    reloadFailureKeepsDraft: false,
    syntheticOnly: true,
    states: [] as { state: string; width: number; seriousCritical: number }[],
    cleanedMeeting: false,
    cleanedUser: false,
    retries: info.retry,
  }
  async function scan(state: string) {
    await page.addScriptTag({ content: axe.source })
    await page.evaluate(() => document.fonts.ready.then(() => undefined))
    const impacts = await page.evaluate(async () => {
      const result = await (
        window as typeof window & { axe: typeof axe }
      ).axe.run(document)
      return result.violations
        .filter((v) => v.impact === 'serious' || v.impact === 'critical')
        .map((v) => ({
          id: v.id,
          impact: v.impact,
          targets: v.nodes.map((n) => n.target),
        }))
    })
    result.states.push({
      state,
      width: page.viewportSize()?.width ?? 1280,
      seriousCritical: impacts.length,
    })
    expect(impacts).toEqual([])
  }
  try {
    await page.setViewportSize({ width: 1280, height: 900 })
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
    const created = await uploadMeeting(
      page,
      'E2E accessibility rerun states',
      30,
    )
    id = created.meeting.id
    await expectReady(page)
    const base = `/api/v1/meetings/${id}`
    const transcript = await (
      await page.request.get(`${base}/transcript`)
    ).json()
    const readySummary = await (
      await page.request.get(`${base}/summary`)
    ).json()
    const jobId = randomUUID()
    let finished = false,
      patchStatus = 409
    // Trạng thái tổng hợp phục vụ axe; không dùng để chứng minh API/worker đúng.
    await page.route(`**${base}/summary`, (route) =>
      route.fulfill({
        json: finished
          ? readySummary
          : { ...readySummary, status: 'failed', content: null },
      }),
    )
    await page.route(`**${base}/jobs`, (route) =>
      route.fulfill({
        status: 202,
        json: { ...jobFixture, id: jobId, meeting_id: id, status: 'queued' },
      }),
    )
    await page.route(`**/api/v1/jobs/${jobId}`, (route) =>
      route.fulfill({
        json: {
          ...jobFixture,
          id: jobId,
          meeting_id: id,
          status: finished ? 'succeeded' : 'running',
        },
      }),
    )
    await page.reload()
    await page
      .getByRole('button', { name: 'Tạo lại tóm tắt', exact: true })
      .click()
    await expect(
      page.getByRole('status', { name: 'Đang tạo tóm tắt…' }),
    ).toHaveAttribute('aria-busy', 'true')
    await scan('summary-following-job')
    finished = true
    await expect(
      page.getByText(readySummary.content.overview, { exact: true }),
    ).toBeVisible()
    await page.route(`**${base}/segments/*`, (route) =>
      route.fulfill({
        status: patchStatus,
        json: {
          error: {
            code: patchStatus === 409 ? 'JOB_ALREADY_ACTIVE' : 'NOT_FOUND',
            message: 'CANARY_PRIVATE',
          },
        },
      }),
    )
    await page
      .getByRole('button', {
        name: `Sửa đoạn ${transcript.segments[0].id}`,
        exact: true,
      })
      .click()
    await page
      .getByRole('textbox', { name: 'Chỉnh sửa transcript' })
      .fill('Bản nháp tổng hợp kiểm khả năng tiếp cận')
    await page
      .getByRole('button', { name: 'Lưu thay đổi', exact: true })
      .click()
    await expect(page.getByRole('alert')).toContainText(
      'Cuộc họp đang được xử lý',
    )
    await scan('edit-refused-active-job')
    patchStatus = 404
    await page
      .getByRole('button', { name: 'Lưu thay đổi', exact: true })
      .click()
    await expect(page.getByRole('alert')).toContainText(
      'Transcript đã được xử lý lại',
    )
    await expect(
      page.getByRole('button', { name: 'Tải lại transcript', exact: true }),
    ).toBeVisible()
    await page.route(`**${base}/transcript`, (route) =>
      route.fulfill({
        status: 503,
        json: {
          error: { code: 'SERVICE_UNAVAILABLE', message: 'CANARY_PRIVATE' },
        },
      }),
    )
    await page
      .getByRole('button', { name: 'Tải lại transcript', exact: true })
      .click()
    await expect(
      page.getByText(
        'Không tải lại được transcript. Bản nháp vẫn được giữ; hãy thử lại.',
      ),
    ).toBeVisible()
    await expect(
      page.getByRole('textbox', { name: 'Chỉnh sửa transcript' }),
    ).toHaveValue('Bản nháp tổng hợp kiểm khả năng tiếp cận')
    result.reloadFailureKeepsDraft = true
    await scan('transcript-replaced')
    // Chỉ giữ trạng thái danh sách bằng response tổng hợp cho axe; test API thật nằm ở spec riêng.
    const list = await (await page.request.get('/api/v1/meetings')).json()
    await page.route('**/api/v1/meetings?*', (route) =>
      route.fulfill({
        json: {
          ...list,
          items: list.items.map((item: { id: string }) =>
            item.id === id
              ? { ...item, status: 'ready', latest_job_status: 'running' }
              : item,
          ),
        },
      }),
    )
    await page.goto('/meetings')
    const row = page.locator(`a.meeting-row[href="/meetings/${id}"]`)
    await expect(row.locator('.status-label')).toHaveText('Đang xử lý lại')
    await expect(row).toHaveAccessibleName(/Đang xử lý lại/)
    await scan('meeting-list-rerun')
    await page.unrouteAll({ behavior: 'wait' })
    await page.goto(`/meetings/${id}`)
    await page.getByRole('button', { name: 'Chỉnh sửa', exact: true }).click()
    await page
      .getByRole('textbox', { name: 'Chỉnh sửa tổng quan' })
      .fill('Nháp tổng hợp để đối chiếu bản mới')
    await page.route(`**${base}/summary`, (route) =>
      route.request().method() === 'PUT'
        ? route.fulfill({
            status: 409,
            json: {
              error: { code: 'VERSION_CONFLICT', message: 'CANARY_PRIVATE' },
            },
          })
        : route.fulfill({
            json: {
              ...readySummary,
              version: readySummary.version + 1,
              content: {
                ...readySummary.content,
                overview: 'Bản AI tổng hợp mới sau chạy lại',
              },
            },
          }),
    )
    await page.getByRole('button', { name: 'Lưu', exact: true }).click()
    const summaryConflict = page.getByRole('alertdialog', {
      name: 'Tóm tắt đã thay đổi',
    })
    await summaryConflict.getByRole('button', { name: 'Xem bản mới' }).click()
    await expect(
      summaryConflict.getByText('Bản AI tổng hợp mới sau chạy lại', {
        exact: true,
      }),
    ).toBeVisible()
    await scan('summary-rerun-conflict')
    await page.screenshot({
      path: info.outputPath('summary-conflict-desktop.png'),
    })
    await summaryConflict.getByRole('button', { name: 'Để sau' }).click()
    await page.setViewportSize({ width: 375, height: 812 })
    await page
      .getByRole('navigation', { name: 'Nội dung cuộc họp' })
      .getByRole('button', { name: 'Tóm tắt', exact: true })
      .click()
    await page.getByRole('button', { name: 'Lưu', exact: true }).click()
    await page
      .getByRole('alertdialog')
      .getByRole('button', { name: 'Xem bản mới' })
      .click()
    await expect(
      page
        .getByRole('alertdialog')
        .getByText('Bản AI tổng hợp mới sau chạy lại', { exact: true }),
    ).toBeVisible()
    await scan('summary-rerun-conflict-mobile')
    await page.screenshot({
      path: info.outputPath('summary-conflict-mobile.png'),
    })
    await page
      .getByRole('alertdialog')
      .getByRole('button', { name: 'Để sau' })
      .click()
    await page.setViewportSize({ width: 1280, height: 900 })
    const taskList = await (
      await page.request.get(`${base}/action-items`)
    ).json()
    const oldTask = taskList.items[0]
    let taskReplaced = false
    const freshTask = {
      ...oldTask,
      id: randomUUID(),
      description: 'Công việc AI tổng hợp mới',
    }
    await page.route(`**${base}/action-items`, (route) =>
      route.fulfill({
        json: { ...taskList, items: [taskReplaced ? freshTask : oldTask] },
      }),
    )
    await page.route(`**${base}/action-items/${oldTask.id}`, (route) => {
      taskReplaced = true
      return route.fulfill({
        status: 404,
        json: { error: { code: 'NOT_FOUND', message: 'CANARY_PRIVATE' } },
      })
    })
    await page
      .locator('.notes-tabs')
      .getByRole('button', { name: /^Công việc/ })
      .click()
    await page
      .getByRole('button', { name: `Sửa công việc ${oldTask.id}` })
      .click()
    await page
      .getByRole('textbox', { name: 'Sửa nội dung' })
      .fill('Nháp công việc tổng hợp cần giữ')
    await page.getByRole('button', { name: 'Lưu công việc' }).click()
    await page
      .getByRole('button', { name: 'Tải lại danh sách công việc' })
      .click()
    await expect(
      page.getByRole('textbox', { name: 'Bản nháp công việc cũ' }),
    ).toHaveValue('Nháp công việc tổng hợp cần giữ')
    await scan('task-replaced-draft')
    await page.screenshot({
      path: info.outputPath('task-replaced-desktop.png'),
    })
    await page.setViewportSize({ width: 375, height: 812 })
    await page
      .getByRole('navigation', { name: 'Nội dung cuộc họp' })
      .getByRole('button', { name: 'Việc cần làm', exact: true })
      .click()
    await expect(
      page.getByRole('textbox', { name: 'Bản nháp công việc cũ' }),
    ).toBeVisible()
    await scan('task-replaced-draft-mobile')
    await page.screenshot({ path: info.outputPath('task-replaced-mobile.png') })
  } finally {
    try {
      if (id) {
        expect(
          (await page.request.delete(`/api/v1/meetings/${id}`)).status(),
        ).toBe(204)
        result.cleanedMeeting = true
      }
    } finally {
      expect((await page.request.delete('/api/v1/auth/me')).status()).toBe(204)
      result.cleanedUser = true
      await writeFile(
        info.outputPath('rerun-states-accessibility-result.json'),
        JSON.stringify(result, null, 2) + '\n',
        'utf8',
      )
    }
  }
})
