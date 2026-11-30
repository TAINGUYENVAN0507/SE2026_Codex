import { randomUUID } from 'node:crypto'
import { writeFile } from 'node:fs/promises'
import { test, expect } from '@playwright/test'
import {
  createSyntheticUser,
  expireSyntheticAudio,
} from '../backend-fixtures.js'
import { uploadMeeting } from '../meeting.js'
import type { components } from '../../src/api/schema.js'

test('FE-19/12: retry summary after audio expiry accepts 202 and preserves transcript', async ({
  page,
}, info) => {
  if (process.env.E2E_MANUAL_WORKER)
    throw new Error('Không đặt E2E_MANUAL_WORKER; cần worker thật của stack.')
  const owner = await createSyntheticUser(randomUUID())
  const password = process.env.SEED_DEMO_PASSWORD!
  let meetingId: string | undefined
  const result = {
    scenario: process.env.FAKE_SCENARIO,
    audioExpired: false,
    retryAccepted: 0,
    retryFromStage: '',
    distinctJob: false,
    rerunFailed: false,
    transcriptPreserved: false,
    cleanedMeeting: false,
    cleanedUser: false,
    retries: info.retry,
    apiInterception: false,
    syntheticOnly: true,
    pageErrors: [] as string[],
  }
  page.on('pageerror', (error) => result.pageErrors.push(error.name))
  try {
    expect(
      (
        await page.request.post('/api/v1/auth/login', {
          data: { email: owner.email, password },
        })
      ).status(),
    ).toBe(200)
    const created = await uploadMeeting(page, 'E2E expired audio summary retry')
    meetingId = created.meeting.id
    const base = `/api/v1/meetings/${meetingId}`
    await expect
      .poll(async () => (await (await page.request.get(base)).json()).status)
      .toBe('partial')
    const before = (await (
      await page.request.get(`${base}/transcript`)
    ).json()) as components['schemas']['TranscriptOut']
    expect(before.segments!.length).toBeGreaterThan(0)
    const expired = await expireSyntheticAudio(meetingId)
    expect(expired.audio_removed).toBe(true)
    expect(expired.transcript_preserved).toBe(true)
    expect((await page.request.get(`${base}/audio`)).status()).toBe(410)
    await page.reload()
    await expect(
      page.getByText('Audio đã hết hạn lưu trữ', { exact: true }),
    ).toBeVisible()
    const transcript = page.getByRole('region', {
      name: 'Transcript',
      exact: true,
    })
    await expect(
      transcript.getByText(before.segments![0].text, { exact: true }),
    ).toBeVisible()
    result.audioExpired = true
    const accepted = page.waitForResponse(
      (response) =>
        response.request().method() === 'POST' &&
        response.url().endsWith(`${base}/jobs`),
    )
    await page
      .getByRole('button', { name: 'Tạo lại tóm tắt', exact: true })
      .click()
    const response = await accepted
    result.retryAccepted = response.status()
    expect(result.retryAccepted).toBe(202)
    result.retryFromStage = response.request().postDataJSON().from_stage
    expect(result.retryFromStage).toBe('summarize')
    const job = (await response.json()) as components['schemas']['JobOut']
    expect(job.id).not.toBe(created.job.id)
    result.distinctJob = true
    await expect
      .poll(
        async () =>
          (await (await page.request.get(`/api/v1/jobs/${job.id}`)).json())
            .status,
        { timeout: 90_000 },
      )
      .toBe('failed')
    result.rerunFailed = true
    await expect
      .poll(async () => (await (await page.request.get(base)).json()).status)
      .toBe('partial')
    await expect(
      page.getByRole('button', { name: 'Tạo lại tóm tắt', exact: true }),
    ).toBeVisible()
    await expect(
      transcript.getByText(before.segments![0].text, { exact: true }),
    ).toBeVisible()
    const after = await page.request.get(`${base}/transcript`)
    expect(after.status()).toBe(200)
    expect(await after.json()).toEqual(before)
    result.transcriptPreserved = true
    await page.reload()
    await expect(
      transcript.getByText(before.segments![0].text, { exact: true }),
    ).toBeVisible()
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
        info.outputPath('expired-summary-retry-result.json'),
        JSON.stringify(result, null, 2) + '\n',
        'utf8',
      )
    }
  }
})
