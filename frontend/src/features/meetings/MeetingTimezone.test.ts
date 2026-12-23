import { expect, it } from 'vitest'
import { apiMeetingToView } from './apiModel'
import { meetingDay } from './dateTime'
import type { MeetingDetail, TranscriptData } from '../../api/client'
import meetingFixture from '../../../../contracts/fixtures/api/meeting_processing.json'
import transcriptFixture from '../../../../contracts/fixtures/api/transcript_ready.json'

it('Z01: meeting time uses Vietnam time independently of the computer timezone', () => {
  const view = apiMeetingToView(
    {
      ...meetingFixture,
      meeting_date: null,
      created_at: '2026-12-20T00:30:00Z',
    } as MeetingDetail,
    transcriptFixture as TranscriptData,
  )
  expect(view.time).toBe('07:30')
})
it('derives the fallback date across midnight without changing an explicitly supplied date', () => {
  const base = {
    ...meetingFixture,
    created_at: '2026-12-19T18:30:00Z',
  } as MeetingDetail
  const fallback = apiMeetingToView(
    { ...base, meeting_date: null },
    transcriptFixture as TranscriptData,
  )
  expect(fallback.date).toBe('2026-12-20')
  expect(fallback.time).toBe('01:30')
  expect(
    apiMeetingToView(
      { ...base, meeting_date: '2026-12-18' },
      transcriptFixture as TranscriptData,
    ).date,
  ).toBe('2026-12-18')
  expect(meetingDay('2026-12-19T18:30:00Z')).toBe('2026-12-20')
})
