import { useEffect, useState } from 'react'
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import type { MeetingDetail, TranscriptData } from '../../api/client'
import type { Meeting } from './model'
import { apiMeetingToView } from './apiModel'
import { Transcript } from './Transcript'
import meeting from '../../../../contracts/fixtures/api/meeting_processing.json'
import transcript from '../../../../contracts/fixtures/api/transcript_ready.json'

const server = setupServer()
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(() => {
  cleanup()
  server.resetHandlers()
})
afterAll(() => server.close())
let latest: Meeting
function Harness() {
  const [data, setData] = useState(() =>
    apiMeetingToView(meeting as MeetingDetail, transcript as TranscriptData),
  )
  useEffect(() => {
    latest = data
  }, [data])
  return (
    <Transcript
      meeting={data}
      position={0}
      onSeek={() => {}}
      onUpdate={(transform) => setData(transform)}
    />
  )
}
const refused = () =>
  HttpResponse.json(
    { error: { code: 'JOB_ALREADY_ACTIVE', message: 'CANARY_RAW_PRIVATE' } },
    { status: 409 },
  )
async function expectRefusal() {
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'Cuộc họp đang được xử lý. Hãy theo dõi tiến độ hiện tại.',
  )
  expect(screen.getByRole('alert')).not.toHaveTextContent('CANARY')
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
}
const first = transcript.segments[0]

it('FE-16/20: segment text rejected by an active job keeps its draft/version and can be saved manually', async () => {
  const bodies: { text: string; version: number }[] = []
  server.use(
    http.patch(
      '*/api/v1/meetings/:id/segments/:segment',
      async ({ request }) => {
        const body = (await request.json()) as { text: string; version: number }
        bodies.push(body)
        return bodies.length === 1
          ? refused()
          : HttpResponse.json({
              ...first,
              text: body.text,
              version: body.version + 1,
              is_edited: true,
            })
      },
    ),
  )
  render(<Harness />)
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: `Sửa đoạn ${first.id}` }))
  const field = screen.getByRole('textbox', { name: 'Chỉnh sửa transcript' })
  fireEvent.change(field, {
    target: { value: 'Bản nháp đang đợi job kết thúc' },
  })
  await user.click(screen.getByRole('button', { name: 'Lưu thay đổi' }))
  await expectRefusal()
  expect(field).toHaveValue('Bản nháp đang đợi job kết thúc')
  expect(latest.segments[0].version).toBe(first.version)
  expect(latest.segments[0].text).toBe(first.text)
  expect(bodies).toHaveLength(1)
  await user.click(screen.getByRole('button', { name: 'Lưu thay đổi' }))
  expect(
    await screen.findByText('Bản nháp đang đợi job kết thúc'),
  ).toBeVisible()
  expect(bodies).toEqual([
    { text: 'Bản nháp đang đợi job kết thúc', version: first.version },
    { text: 'Bản nháp đang đợi job kết thúc', version: first.version },
  ])
  expect(latest.segments[0].version).toBe(first.version + 1)
})

it('FE-16/20: speaker assignment rejected by an active job rolls back without losing typed transcript', async () => {
  const bodies: { speaker_id: string; version: number }[] = []
  const target = transcript.speakers[1].id
  server.use(
    http.patch(
      '*/api/v1/meetings/:id/segments/:segment',
      async ({ request }) => {
        const body = (await request.json()) as {
          speaker_id: string
          version: number
        }
        bodies.push(body)
        return bodies.length === 1
          ? refused()
          : HttpResponse.json({
              ...first,
              speaker_id: body.speaker_id,
              version: body.version + 1,
              is_edited: true,
            })
      },
    ),
  )
  render(<Harness />)
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: `Sửa đoạn ${first.id}` }))
  const field = screen.getByRole('textbox', { name: 'Chỉnh sửa transcript' })
  fireEvent.change(field, {
    target: { value: 'Chữ chưa lưu khi đổi người nói' },
  })
  const select = screen.getByRole('combobox', {
    name: `Người nói đoạn ${first.id}`,
  })
  await user.selectOptions(select, target)
  await expectRefusal()
  expect(field).toHaveValue('Chữ chưa lưu khi đổi người nói')
  expect(select).toHaveValue(first.speaker_id)
  expect(latest.segments[0].version).toBe(first.version)
  expect(bodies).toHaveLength(1)
  await user.selectOptions(select, target)
  await waitFor(() =>
    expect(latest.segments[0].version).toBe(first.version + 1),
  )
  expect(select).toHaveValue(target)
  expect(field).toHaveValue('Chữ chưa lưu khi đổi người nói')
  expect(bodies).toEqual([
    { speaker_id: target, version: first.version },
    { speaker_id: target, version: first.version },
  ])
})

it('FE-16/20: speaker rename rejected by an active job keeps its draft/version and can be saved manually', async () => {
  const speaker = transcript.speakers[0]
  const bodies: { display_name: string; version: number }[] = []
  server.use(
    http.patch(
      '*/api/v1/meetings/:id/speakers/:speaker',
      async ({ request }) => {
        const body = (await request.json()) as {
          display_name: string
          version: number
        }
        bodies.push(body)
        return bodies.length === 1
          ? refused()
          : HttpResponse.json({
              ...speaker,
              ...body,
              version: body.version + 1,
            })
      },
    ),
  )
  render(<Harness />)
  const user = userEvent.setup()
  await user.click(
    screen.getByRole('button', { name: `Đổi tên ${speaker.display_name}` }),
  )
  const field = screen.getByRole('textbox', {
    name: `Tên mới của ${speaker.display_name}`,
  })
  fireEvent.change(field, { target: { value: 'Tên cần giữ khi job còn chạy' } })
  await user.click(screen.getByRole('button', { name: 'Lưu' }))
  await expectRefusal()
  expect(field).toHaveValue('Tên cần giữ khi job còn chạy')
  expect(latest.speakers[0].version).toBe(speaker.version)
  expect(latest.speakers[0].name).toBe(speaker.display_name)
  expect(bodies).toHaveLength(1)
  await user.click(screen.getByRole('button', { name: 'Lưu' }))
  await waitFor(() =>
    expect(latest.speakers[0].version).toBe(speaker.version + 1),
  )
  expect(
    screen.getAllByText('Tên cần giữ khi job còn chạy').length,
  ).toBeGreaterThan(0)
  expect(bodies).toEqual([
    { display_name: 'Tên cần giữ khi job còn chạy', version: speaker.version },
    { display_name: 'Tên cần giữ khi job còn chạy', version: speaker.version },
  ])
})
