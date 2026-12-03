import { useState } from 'react'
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
import {
  getTranscript,
  type MeetingDetail,
  type TranscriptData,
} from '../../api/client'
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
function Harness() {
  const [data, setData] = useState(() =>
    apiMeetingToView(meeting as MeetingDetail, transcript as TranscriptData),
  )
  return (
    <Transcript
      meeting={data}
      position={0}
      onSeek={() => {}}
      onUpdate={(transform) => setData(transform)}
      onReloadTranscript={async () => {
        const next = await getTranscript(meeting.id)
        setData(apiMeetingToView(meeting as MeetingDetail, next))
      }}
    />
  )
}
it.each(['text', 'assignment', 'name'] as const)(
  'FE-16/20: a replaced %s keeps typed text and offers a transcript reload',
  async (kind) => {
    let reads = 0,
      patches = 0
    server.use(
      http.patch('*/api/v1/meetings/:id/segments/:segment', () => {
        patches++
        return HttpResponse.json(
          { error: { code: 'NOT_FOUND', message: 'CANARY_PRIVATE' } },
          { status: 404 },
        )
      }),
      http.patch('*/api/v1/meetings/:id/speakers/:speaker', () => {
        patches++
        return HttpResponse.json(
          { error: { code: 'NOT_FOUND', message: 'CANARY_PRIVATE' } },
          { status: 404 },
        )
      }),
      http.get('*/api/v1/meetings/:id/transcript', () => {
        reads++
        return HttpResponse.json({
          ...transcript,
          speakers: [
            {
              ...transcript.speakers[0],
              id: '11111111-2222-4333-8444-555555555555',
              display_name: 'Người nói mới',
            },
          ],
          segments: [
            {
              ...transcript.segments[0],
              id: 'aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee',
              speaker_id: '11111111-2222-4333-8444-555555555555',
              text: 'Nội dung transcript mới',
            },
          ],
        })
      }),
    )
    render(<Harness />)
    const user = userEvent.setup()
    if (kind === 'name')
      await user.click(
        screen.getByRole('button', { name: 'Đổi tên Chị Lan (PM)' }),
      )
    else
      await user.click(
        screen.getByRole('button', {
          name: `Sửa đoạn ${transcript.segments[0].id}`,
        }),
      )
    const field = screen.getByRole('textbox', {
      name:
        kind === 'name' ? 'Tên mới của Chị Lan (PM)' : 'Chỉnh sửa transcript',
    })
    fireEvent.change(field, { target: { value: 'Bản nháp cần chép lại' } })
    if (kind === 'assignment')
      await user.selectOptions(
        screen.getByRole('combobox', {
          name: `Người nói đoạn ${transcript.segments[0].id}`,
        }),
        transcript.speakers[1].id,
      )
    else
      await user.click(
        screen.getByRole('button', {
          name: kind === 'name' ? 'Lưu' : 'Lưu thay đổi',
        }),
      )
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Transcript đã được xử lý lại',
    )
    expect(screen.getByRole('alert')).not.toHaveTextContent('CANARY')
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(field).toHaveValue('Bản nháp cần chép lại')
    expect(reads).toBe(0)
    expect(patches).toBe(1)
    await user.click(screen.getByRole('button', { name: 'Tải lại transcript' }))
    expect(await screen.findByText('Nội dung transcript mới')).toBeVisible()
    expect(
      screen.getByRole('textbox', {
        name:
          kind === 'name'
            ? 'Tên nháp từ transcript cũ'
            : 'Bản nháp từ transcript cũ',
      }),
    ).toHaveValue('Bản nháp cần chép lại')
    await waitFor(() => expect(reads).toBe(1))
    expect(patches).toBe(1)
  },
)
