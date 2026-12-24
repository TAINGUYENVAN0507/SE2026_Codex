import { http, HttpResponse } from 'msw'
import { samplePdf } from './samplePdf'
import shared from '../../../contracts/fixtures/api/meeting_list_shared.json'
import base from '../../../contracts/fixtures/api/meeting_processing.json'
import transcript from '../../../contracts/fixtures/api/transcript_ready.json'
import summary from '../../../contracts/fixtures/api/summary_ready.json'
import tasks from '../../../contracts/fixtures/api/action_items.json'
const meeting = shared.items[0],
  path = '*/api/v1/meetings/' + meeting.id
export const sharedMeetingHandlers = [
  http.get(path, () =>
    HttpResponse.json({
      ...base,
      ...meeting,
      latest_job_id: null,
      latest_job: null,
    }),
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
    const format = url.searchParams.get('format') || 'txt'
    if (!['txt', 'md', 'json', 'pdf'].includes(format))
      return HttpResponse.json(
        { error: { code: 'BAD_REQUEST', message: 'Tùy chọn không hợp lệ.' } },
        { status: 422 },
      )
    const data = {
      schema_version: '1.1',
      variant: 'current',
      meeting: {
        id: meeting.id,
        title: meeting.title,
        meeting_date: meeting.meeting_date,
        duration_sec: meeting.duration_sec,
      },
      speakers: transcript.speakers.map((s) => ({
        id: s.id,
        name: s.display_name,
      })),
      segments: transcript.segments.map((s) => ({
        id: s.id,
        start_sec: s.start_sec,
        end_sec: s.end_sec,
        speaker_id: s.speaker_id,
        text: s.text,
      })),
      summary: summary.content,
      action_items: tasks.items.map((t) => ({
        id: t.id,
        description: t.description,
        assignee_name: t.assignee_name,
        due_date: t.due_date,
        due_date_text: t.due_date_text,
        status: t.status,
        source: t.source,
        evidence_segment_ids: t.evidence_segment_ids,
      })),
    }
    const lines = data.segments
      .map(
        (s) =>
          `[${s.start_sec}s] ${data.speakers.find((p) => p.id === s.speaker_id)?.name || 'Chưa xác định'}: ${s.text}`,
      )
      .join('\n')
    const content =
      format === 'pdf'
        ? samplePdf()
        : format === 'json'
          ? JSON.stringify(data, null, 2)
          : format === 'md'
            ? `# ${meeting.title}\n\n## Tóm tắt\n\n${summary.content.overview}\n\n## Transcript\n\n${lines}\n`
            : `${meeting.title}\n\n${lines}\n`
    return new HttpResponse(content, {
      headers: {
        'Content-Type':
          format === 'pdf'
            ? 'application/pdf'
            : format === 'json'
              ? 'application/json; charset=utf-8'
              : format === 'md'
                ? 'text/markdown; charset=utf-8'
                : 'text/plain; charset=utf-8',
        'Content-Disposition': `attachment; filename="bien-ban.${format}"`,
      },
    })
  }),
]
