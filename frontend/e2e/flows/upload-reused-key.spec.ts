import { randomUUID } from 'node:crypto'
import { writeFile } from 'node:fs/promises'
import { test, expect } from '@playwright/test'
import { createSyntheticUser } from '../backend-fixtures.js'
import { syntheticWav } from '../audio.js'

test('FE-05/17: a real 422 reused key keeps the upload and a manual retry uses a fresh key', async ({
  page,
}, info) => {
  if (process.env.E2E_MANUAL_WORKER) throw new Error('Cần worker của stack.')
  const owner = await createSyntheticUser(randomUUID()),
    ids = new Set<string>(),
    key = randomUUID()
  const result = {
    firstUpload: 0,
    reusedStatus: 0,
    retryStatus: 0,
    uiPosts: 0,
    uiKeyRotated: false,
    secondFilePreserved: false,
    fileKept: false,
    totalMeetings: 0,
    cleanedMeetings: 0,
    cleanedUser: false,
    retries: info.retry,
    headerOnlyInterception: true,
    syntheticOnly: true,
    pageErrors: [] as string[],
  }
  let originalUiKey: string | undefined, secondKey: string | undefined
  page.on('pageerror', (error) => result.pageErrors.push(error.name))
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
    const audio = syntheticWav(4)
    const seeded = await page.request.post('/api/v1/meetings', {
      headers: { 'Idempotency-Key': key },
      multipart: {
        title: 'E2E first reused-key upload',
        consent_confirmed: 'true',
        source: 'upload',
        file: {
          name: audio.name,
          mimeType: audio.mimeType,
          buffer: audio.buffer,
        },
      },
    })
    result.firstUpload = seeded.status()
    expect(result.firstUpload).toBe(201)
    const firstId = (await seeded.json()).meeting.id
    ids.add(firstId)
    await expect
      .poll(
        async () =>
          (await (await page.request.get(`/api/v1/meetings/${firstId}`)).json())
            .status,
        { timeout: 90000 },
      )
      .toBe('ready')
    await page.goto('/meetings/new')
    const input = page.getByLabel('Chọn file audio', { exact: true })
    await expect(input).toBeEnabled()
    const second = { ...syntheticWav(5), name: 'e2e-another.wav' }
    await input.setInputFiles(second)
    await page
      .getByRole('textbox', { name: 'Tên cuộc họp' })
      .fill('E2E another reused-key upload')
    await page.getByRole('checkbox').check()
    // Chỉ thay header của POST giao diện đầu tiên; giữ nguyên body và response API thật.
    await page.route('**/api/v1/meetings', async (route) => {
      if (route.request().method() !== 'POST') {
        await route.continue()
        return
      }
      result.uiPosts++
      if (result.uiPosts === 1) {
        originalUiKey = route.request().headers()['idempotency-key']
        await route.continue({
          headers: { ...route.request().headers(), 'idempotency-key': key },
        })
      } else {
        secondKey = route.request().headers()['idempotency-key']
        result.secondFilePreserved =
          route.request().postDataBuffer()?.includes(second.buffer) ?? false
        await route.continue()
      }
    })
    const refused = page.waitForResponse(
      (r) =>
        r.request().method() === 'POST' && r.url().endsWith('/api/v1/meetings'),
    )
    await page
      .getByRole('button', { name: 'Tạo biên bản', exact: true })
      .click()
    const response = await refused
    result.reusedStatus = response.status()
    expect(result.reusedStatus).toBe(422)
    expect((await response.json()).error.code).toBe('IDEMPOTENCY_KEY_REUSED')
    await expect(page.getByRole('alert')).toContainText(
      'Yêu cầu này bị trùng với một nội dung khác. Hãy bấm gửi lại.',
    )
    await expect(page.getByText(second.name, { exact: true })).toBeVisible()
    await expect(
      page.getByRole('textbox', { name: 'Tên cuộc họp' }),
    ).toHaveValue('E2E another reused-key upload')
    result.fileKept = true
    expect(result.uiPosts).toBe(1)
    const accepted = page.waitForResponse(
      (r) =>
        r.request().method() === 'POST' && r.url().endsWith('/api/v1/meetings'),
    )
    await page.getByRole('button', { name: 'Thử tải lại', exact: true }).click()
    const saved = await accepted
    result.retryStatus = saved.status()
    expect(result.retryStatus).toBe(201)
    const created = await saved.json()
    ids.add(created.meeting.id)
    await expect(page).toHaveURL(new RegExp(`/meetings/${created.meeting.id}$`))
    expect(secondKey).toBeTruthy()
    expect(secondKey).not.toBe(key)
    expect(secondKey).not.toBe(originalUiKey)
    result.uiKeyRotated = true
    expect(result.secondFilePreserved).toBe(true)
    const list = await (await page.request.get('/api/v1/meetings')).json()
    result.totalMeetings = list.total
    expect(result.totalMeetings).toBe(2)
    expect(result.uiPosts).toBe(2)
    expect(result.pageErrors).toEqual([])
    await expect
      .poll(
        async () =>
          (
            await (
              await page.request.get(`/api/v1/meetings/${created.meeting.id}`)
            ).json()
          ).status,
        { timeout: 90000 },
      )
      .toBe('ready')
  } finally {
    try {
      for (const id of ids) {
        expect(
          (await page.request.delete(`/api/v1/meetings/${id}`)).status(),
        ).toBe(204)
        result.cleanedMeetings++
      }
    } finally {
      expect((await page.request.delete('/api/v1/auth/me')).status()).toBe(204)
      result.cleanedUser = true
      await writeFile(
        info.outputPath('upload-reused-key-result.json'),
        JSON.stringify(result, null, 2) + '\n',
        'utf8',
      )
    }
  }
})
