import { randomUUID } from 'node:crypto'
import { writeFile } from 'node:fs/promises'
import { test, expect } from '@playwright/test'
import { createSyntheticUser } from '../backend-fixtures.js'
import { uploadMeeting, expectReady } from '../meeting.js'
import type { components } from '../../src/api/schema.js'

test('FE-16/17: an edit refused during a rerun keeps its draft and new segments appear automatically', async ({
  page,
}, info) => {
  if (process.env.E2E_MANUAL_WORKER)
    throw new Error('Cần worker của stack, không đặt E2E_MANUAL_WORKER.')
  const owner = await createSyntheticUser(randomUUID())
  let id: string | undefined
  let track = false
  const result = {
    scenario: process.env.FAKE_SCENARIO,
    rerunAccepted: 0,
    editRefused: 0,
    draftKept: false,
    newSegmentVisible: false,
    oldDraftKeptAfterRerun: false,
    navigations: 0,
    cleanedMeeting: false,
    cleanedUser: false,
    retries: info.retry,
    apiInterception: false,
    syntheticOnly: true,
    pageErrors: [] as string[],
  }
  page.on('pageerror', (error) => result.pageErrors.push(error.name))
  page.on('framenavigated', (frame) => {
    if (track && frame === page.mainFrame()) result.navigations++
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
      'E2E edit refused during rerun',
      30,
    )
    id = created.meeting.id
    await expectReady(page)
    const base = `/api/v1/meetings/${id}`
    const before = (await (
      await page.request.get(`${base}/transcript`)
    ).json()) as components['schemas']['TranscriptOut']
    const old = before.segments![0]
    const accepted = await page.request.post(`${base}/jobs`, {
      headers: { 'Idempotency-Key': randomUUID() },
      data: { from_stage: 'asr' },
    })
    result.rerunAccepted = accepted.status()
    expect(result.rerunAccepted).toBe(202)
    const job = (await accepted.json()) as components['schemas']['JobOut']
    track = true
    await page
      .getByRole('button', { name: `Sửa đoạn ${old.id}`, exact: true })
      .click()
    const field = page.getByRole('textbox', { name: 'Chỉnh sửa transcript' })
    await field.fill('Bản nháp tổng hợp cần giữ khi chạy lại')
    const patch = page.waitForResponse(
      (response) =>
        response.request().method() === 'PATCH' &&
        response.url().endsWith(`/segments/${old.id}`),
    )
    await page
      .getByRole('button', { name: 'Lưu thay đổi', exact: true })
      .click()
    const refused = await patch
    result.editRefused = refused.status()
    expect(result.editRefused).toBe(409)
    expect((await refused.json()).error.code).toBe('JOB_ALREADY_ACTIVE')
    await expect(page.getByRole('alert')).toContainText(
      'Cuộc họp đang được xử lý',
    )
    await expect(field).toHaveValue('Bản nháp tổng hợp cần giữ khi chạy lại')
    result.draftKept = true
    await expect(page.getByRole('alertdialog')).toHaveCount(0)
    await expect
      .poll(
        async () =>
          (await (await page.request.get(`/api/v1/jobs/${job.id}`)).json())
            .status,
        { timeout: 90000 },
      )
      .toBe('succeeded')
    const after = (await (
      await page.request.get(`${base}/transcript`)
    ).json()) as components['schemas']['TranscriptOut']
    expect(after.segments![0].id).not.toBe(old.id)
    await expect(
      page.getByRole('button', {
        name: `Sửa đoạn ${after.segments![0].id}`,
        exact: true,
      }),
    ).toBeVisible()
    result.newSegmentVisible = true
    await expect(
      page.getByRole('textbox', { name: 'Bản nháp từ transcript cũ' }),
    ).toHaveValue('Bản nháp tổng hợp cần giữ khi chạy lại')
    result.oldDraftKeptAfterRerun = true
    expect(result.navigations).toBe(0)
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
        info.outputPath('rerun-edit-refused-result.json'),
        JSON.stringify(result, null, 2) + '\n',
        'utf8',
      )
    }
  }
})
