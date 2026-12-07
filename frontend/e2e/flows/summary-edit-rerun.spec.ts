import { randomUUID } from 'node:crypto'
import { writeFile } from 'node:fs/promises'
import { test, expect } from '@playwright/test'
import { createSyntheticUser } from '../backend-fixtures.js'
import { uploadMeeting, expectReady } from '../meeting.js'

test('FE-12/17: a saved summary edit remains after a summary rerun without a reload', async ({
  page,
}, info) => {
  if (process.env.E2E_MANUAL_WORKER) throw new Error('Cần worker của stack.')
  const owner = await createSyntheticUser(randomUUID())
  let id: string | undefined,
    track = false
  const result = {
    scenario: process.env.FAKE_SCENARIO,
    accepted: 0,
    savedVersion: 0,
    persisted: false,
    navigationsAfterRerun: 0,
    cleanedMeeting: false,
    cleanedUser: false,
    retries: info.retry,
    apiInterception: false,
    syntheticOnly: true,
    pageErrors: [] as string[],
  }
  page.on('pageerror', (error) => result.pageErrors.push(error.name))
  page.on('framenavigated', (frame) => {
    if (track && frame === page.mainFrame()) result.navigationsAfterRerun++
  })
  try {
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
      'E2E summary edit survives a rerun',
      30,
    )
    id = created.meeting.id
    await expectReady(page)
    const base = `/api/v1/meetings/${id}`
    const overview = 'Bản tóm tắt tổng hợp đã được tôi sửa trước khi chạy lại'
    const original = await (await page.request.get(`${base}/summary`)).json()
    await page.getByRole('button', { name: 'Chỉnh sửa', exact: true }).click()
    await page
      .getByRole('textbox', { name: 'Chỉnh sửa tổng quan' })
      .fill(overview)
    const savedResponse = page.waitForResponse(
      (r) =>
        r.request().method() === 'PUT' && r.url().endsWith(`${base}/summary`),
    )
    await page.getByRole('button', { name: 'Lưu', exact: true }).click()
    const saved = await savedResponse
    expect(saved.status()).toBe(200)
    const savedSummary = await saved.json()
    result.savedVersion = savedSummary.version
    expect(result.savedVersion).toBe(original.version + 1)
    await expect(page.getByText(overview, { exact: true })).toBeVisible()
    track = true
    const accepted = await page.request.post(`${base}/jobs`, {
      headers: { 'Idempotency-Key': randomUUID() },
      data: { from_stage: 'summarize' },
    })
    result.accepted = accepted.status()
    expect(result.accepted).toBe(202)
    const job = await accepted.json()
    await expect
      .poll(
        async () =>
          (await (await page.request.get(`/api/v1/jobs/${job.id}`)).json())
            .status,
        { timeout: 90000 },
      )
      .toBe('succeeded')
    const currentResponse = await page.request.get(`${base}/summary`)
    expect(currentResponse.status()).toBe(200)
    const current = await currentResponse.json()
    expect(current.content).toEqual(savedSummary.content)
    expect(current.is_edited).toBe(true)
    expect(current.version).toBe(result.savedVersion)
    await expect(page.getByText(overview, { exact: true })).toBeVisible()
    result.persisted = true
    if (info.repeatEachIndex === 0) {
      await page.screenshot({
        path: info.outputPath('summary-after-rerun-desktop.png'),
      })
      await page.setViewportSize({ width: 375, height: 812 })
      await page
        .getByRole('navigation', { name: 'Nội dung cuộc họp' })
        .getByRole('button', { name: 'Tóm tắt', exact: true })
        .click()
      await expect(page.getByText(overview, { exact: true })).toBeVisible()
      await expect
        .poll(() =>
          page.evaluate(
            () => document.documentElement.scrollWidth <= window.innerWidth,
          ),
        )
        .toBe(true)
      await page.screenshot({
        path: info.outputPath('summary-after-rerun-mobile.png'),
      })
    }
    expect(result.navigationsAfterRerun).toBe(0)
    expect(result.pageErrors).toEqual([])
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
        info.outputPath('summary-edit-rerun-result.json'),
        JSON.stringify(result, null, 2) + '\n',
        'utf8',
      )
    }
  }
})
