import { randomUUID } from 'node:crypto'
import { writeFile } from 'node:fs/promises'
import { test, expect } from '@playwright/test'
import { createSyntheticUser } from '../backend-fixtures.js'
import { uploadMeeting, expectReady } from '../meeting.js'

test('FE-17/20: the meeting list shows an active rerun then finishes without a reload', async ({
  page,
}, info) => {
  if (process.env.E2E_MANUAL_WORKER) throw new Error('Cần worker của stack.')
  const owner = await createSyntheticUser(randomUUID())
  let id: string | undefined,
    track = false
  const result = {
    scenario: process.env.FAKE_SCENARIO,
    accepted: 0,
    activeLabel: false,
    completedLabel: false,
    navigationsAfterList: 0,
    cleanedMeeting: false,
    cleanedUser: false,
    retries: info.retry,
    apiInterception: false,
    syntheticOnly: true,
    pageErrors: [] as string[],
  }
  page.on('pageerror', (error) => result.pageErrors.push(error.name))
  page.on('framenavigated', (frame) => {
    if (track && frame === page.mainFrame()) result.navigationsAfterList++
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
      'E2E list during summary rerun',
      30,
    )
    id = created.meeting.id
    await expectReady(page)
    const base = `/api/v1/meetings/${id}`
    const accepted = await page.request.post(`${base}/jobs`, {
      headers: { 'Idempotency-Key': randomUUID() },
      data: { from_stage: 'summarize' },
    })
    result.accepted = accepted.status()
    expect(result.accepted).toBe(202)
    const job = await accepted.json()
    await page.goto('/meetings')
    track = true
    const row = page.locator(`a.meeting-row[href="/meetings/${id}"]`)
    await expect(row.locator('.status-label')).toHaveText('Đang xử lý lại')
    result.activeLabel = true
    await expect
      .poll(
        async () =>
          (await (await page.request.get(`/api/v1/jobs/${job.id}`)).json())
            .status,
        { timeout: 90000 },
      )
      .toBe('succeeded')
    await expect(row.locator('.status-label')).toHaveText('Đã hoàn thành')
    result.completedLabel = true
    expect(result.navigationsAfterList).toBe(0)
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
        info.outputPath('meeting-list-rerun-result.json'),
        JSON.stringify(result, null, 2) + '\n',
        'utf8',
      )
    }
  }
})
