import { randomUUID } from 'node:crypto'
import { writeFile } from 'node:fs/promises'
import { test, expect } from '@playwright/test'
import { createSyntheticUser } from '../backend-fixtures.js'
import { uploadMeeting } from '../meeting.js'
import type { components } from '../../src/api/schema.js'

test('FE-12/17: a successful summary retry appears without a page reload', async ({
  page,
}, info) => {
  if (process.env.E2E_MANUAL_WORKER)
    throw new Error('Không đặt E2E_MANUAL_WORKER; cần worker thật của stack.')
  expect(process.env.FAKE_SCENARIO).toBe('summary_fail_once')
  const owner = await createSyntheticUser(randomUUID())
  let meetingId: string | undefined
  let countNavigations = false
  const result = {
    scenario: process.env.FAKE_SCENARIO,
    retryAccepted: 0,
    retryFromStage: '',
    retryPosts: 0,
    distinctJob: false,
    activeJobObserved: false,
    retryHiddenWhileActive: false,
    summaryReady: false,
    meetingReady: false,
    contentVisible: false,
    navigationsAfterRetry: 0,
    cleanedMeeting: false,
    cleanedUser: false,
    retries: info.retry,
    apiInterception: false,
    syntheticOnly: true,
    pageErrors: [] as string[],
  }
  page.on('pageerror', (error) => result.pageErrors.push(error.name))
  page.on('framenavigated', (frame) => {
    if (countNavigations && frame === page.mainFrame())
      result.navigationsAfterRetry++
  })
  page.on('request', (request) => {
    if (
      request.method() === 'POST' &&
      request.url().endsWith(`/meetings/${meetingId}/jobs`)
    )
      result.retryPosts++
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
    const created = await uploadMeeting(page, 'E2E successful summary retry')
    meetingId = created.meeting.id
    const base = `/api/v1/meetings/${meetingId}`
    await expect
      .poll(async () => (await (await page.request.get(base)).json()).status)
      .toBe('partial')
    const retry = page.getByRole('button', {
      name: 'Tạo lại tóm tắt',
      exact: true,
    })
    await expect(retry).toBeVisible()
    const accepted = page.waitForResponse(
      (response) =>
        response.request().method() === 'POST' &&
        response.url().endsWith(`${base}/jobs`),
    )
    countNavigations = true
    await retry.click()
    const response = await accepted
    result.retryAccepted = response.status()
    expect(result.retryAccepted).toBe(202)
    result.retryFromStage = response.request().postDataJSON().from_stage
    expect(result.retryFromStage).toBe('summarize')
    const job = (await response.json()) as components['schemas']['JobOut']
    expect(job.id).not.toBe(created.job.id)
    result.distinctJob = true
    const active = await (
      await page.request.get(`/api/v1/jobs/${job.id}`)
    ).json()
    expect(['queued', 'running', 'retry_scheduled']).toContain(active.status)
    result.activeJobObserved = true
    await expect(retry).toHaveCount(0)
    result.retryHiddenWhileActive = true
    await expect
      .poll(
        async () =>
          (await (await page.request.get(`${base}/summary`)).json()).status,
      )
      .toBe('ready')
    const summary = (await (
      await page.request.get(`${base}/summary`)
    ).json()) as components['schemas']['SummaryOut']
    expect(summary.content?.overview).toBeTruthy()
    result.summaryReady = true
    await expect(
      page.getByText(summary.content!.overview, { exact: true }),
    ).toBeVisible()
    result.contentVisible = true
    await expect
      .poll(async () => (await (await page.request.get(base)).json()).status)
      .toBe('ready')
    result.meetingReady = true
    expect(result.navigationsAfterRetry).toBe(0)
    expect(result.retryPosts).toBe(1)
    expect(result.pageErrors).toEqual([])
  } finally {
    try {
      if (meetingId) {
        expect(
          (await page.request.delete(`/api/v1/meetings/${meetingId}`)).status(),
        ).toBe(204)
        result.cleanedMeeting = true
      }
    } finally {
      expect((await page.request.delete('/api/v1/auth/me')).status()).toBe(204)
      result.cleanedUser = true
      await writeFile(
        info.outputPath('summary-retry-success-result.json'),
        JSON.stringify(result, null, 2) + '\n',
        'utf8',
      )
    }
  }
})
