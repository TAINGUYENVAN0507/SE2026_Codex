import { meetingDay, meetingClock } from './dateTime'
import type { MeetingDetail, TranscriptData } from '../../api/client'
import { initials, type Meeting } from './model'

export function apiMeetingToView(
  meeting: MeetingDetail,
  transcript: TranscriptData,
): Meeting {
  return {
    id: meeting.id,
    access: meeting.access ?? 'owner',
    ownerName: meeting.owner_name ?? null,
    version: meeting.version,
    title: meeting.title,
    date: meeting.meeting_date || meetingDay(meeting.created_at),
    time: meetingClock(meeting.created_at),
    duration: meeting.duration_sec || 0,
    summaryFailed: meeting.status === 'partial',
    status:
      meeting.status === 'queued'
        ? 'pending'
        : meeting.status === 'partial'
          ? 'ready'
          : meeting.status,
    speakers: (transcript.speakers || []).map((speaker) => ({
      id: speaker.id,
      name: speaker.display_name,
      initials: initials(speaker.display_name),
      version: speaker.version,
      colorIndex: speaker.color_index,
    })),
    segments: (transcript.segments || [])
      .sort((a, b) => a.start_sec - b.start_sec)
      .map((segment) => ({
        id: segment.id,
        start: segment.start_sec,
        end: segment.end_sec,
        speakerId: segment.speaker_id ?? null,
        aiSpeakerId: segment.ai_speaker_id ?? null,
        version: segment.version,
        text: segment.text,
        originalText: segment.ai_text,
        edited: segment.is_edited || false,
        flags: segment.flags || [],
      })),
    overview: '',
    points: [],
    decisions: [],
    tasks: [],
  }
}
