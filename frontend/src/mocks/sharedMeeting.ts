import { http, HttpResponse } from 'msw'
import shared from '../../../contracts/fixtures/api/meeting_list_shared.json'
import base from '../../../contracts/fixtures/api/meeting_processing.json'
import transcript from '../../../contracts/fixtures/api/transcript_ready.json'
import summary from '../../../contracts/fixtures/api/summary_ready.json'
import tasks from '../../../contracts/fixtures/api/action_items.json'
const meeting = shared.items[0],
  path = '*/api/v1/meetings/' + meeting.id
export const sharedMeetingHandlers = [
  http.get(path, () =>
    HttpResponse.json({ ...base, ...meeting, latest_job: null }),
  ),
  http.get(path + '/transcript', () =>
    HttpResponse.json({
      ...transcript,
      meeting_id: meeting.id,
      segments: transcript.segments.map((s) => ({
        ...s,
        ai_text: s.text,
        ai_speaker_id: s.speaker_id,
        is_edited: false,
      })),
    }),
  ),
  http.get(path + '/summary', () =>
    HttpResponse.json({ ...summary, meeting_id: meeting.id, ai_content: null }),
  ),
  http.get(path + '/action-items', () =>
    HttpResponse.json({
      ...tasks,
      items: tasks.items.map((t) => ({
        ...t,
        meeting_id: meeting.id,
        ai_original: null,
        is_edited: false,
      })),
    }),
  ),
  http.get(path + '/export', ({ request }) => {
    const url = new URL(request.url)
    if (url.searchParams.get('variant') === 'ai_original')
      return HttpResponse.json(
        {
          error: {
            code: 'FORBIDDEN',
            message: 'Không có quyền.',
            details: null,
            request_id: null,
          },
        },
        { status: 403 },
      )
    return new HttpResponse(
      JSON.stringify({
        meeting: meeting.title,
        transcript: transcript.segments.map((s) => s.text),
      }),
      {
        headers: {
          'Content-Disposition': 'attachment; filename="bien-ban.json"',
        },
      },
    )
  }),
]
