import { expect, it } from 'vitest'
import edits from '../../../../contracts/fixtures/api/edits.json'
import { describeEdit, type Edit } from './describeEdit'

const speakers = [
  { id: 'sp-1', display_name: 'Lan' },
  { id: 'sp-2', display_name: 'Minh' },
]
const describe = (edit: Partial<Edit>) =>
  describeEdit({ ...(edits.items[0] as Edit), field: null, ...edit }, speakers)
// PostgreSQL trả khóa JSON theo độ dài tên, không theo thứ tự lúc ghi.
const task = {
  status: 'open',
  due_date: null,
  description: 'Gửi email',
  assignee_name: null,
  assignee_speaker_id: null,
}
const content = {
  overview: 'Họp tuần',
  key_points: [{ text: 'Ý một', evidence_segment_ids: ['s-1'] }],
  decisions: [],
}

it('names the task and the one field that changed', () => {
  expect(
    describe({
      entity_type: 'action_item',
      before: task,
      after: { ...task, due_date: '2026-12-31', assignee_speaker_id: 'sp-1' },
    }),
  ).toEqual({
    title: 'Công việc · Hạn',
    subject: 'Gửi email',
    before: 'Không có',
    after: '31/12/2026',
  })
})

it('labels each value when several fields changed', () => {
  expect(
    describe({
      entity_type: 'action_item',
      before: task,
      after: { ...task, status: 'done', assignee_name: 'Lan' },
    }),
  ).toEqual({
    title: 'Công việc · Cập nhật',
    subject: 'Gửi email',
    before: 'Trạng thái: Chưa hoàn thành\nNgười nhận: Không có',
    after: 'Trạng thái: Đã hoàn thành\nNgười nhận: Lan',
  })
})

it('lists only what a new task has', () => {
  expect(
    describe({
      entity_type: 'action_item',
      action: 'create',
      before: null,
      after: { ...task, due_date: '2026-12-31' },
    }),
  ).toMatchObject({
    title: 'Công việc · Thêm',
    before: 'Không có',
    after: 'Nội dung: Gửi email\nTrạng thái: Chưa hoàn thành\nHạn: 31/12/2026',
  })
})

it('says that a task was deleted instead of showing the deletion time', () => {
  expect(
    describe({
      entity_type: 'action_item',
      action: 'delete',
      before: { description: 'Gửi email', status: 'open', assignee_name: null },
      after: { deleted_at: '2026-12-25T03:52:53Z' },
    }),
  ).toMatchObject({ title: 'Công việc · Xóa', after: 'Đã xóa' })
})

it.each([
  [
    { entity_type: 'speaker', field: 'display_name' },
    { display_name: 'Người nói 1' },
    { display_name: 'Lan' },
    ['Người nói · Tên', 'Người nói 1', 'Lan'],
  ],
  [
    { entity_type: 'meeting', field: 'title' },
    { title: 'Họp' },
    { title: 'Họp tuần 15' },
    ['Cuộc họp · Tên cuộc họp', 'Họp', 'Họp tuần 15'],
  ],
  [
    { entity_type: 'segment', field: 'speaker_id' },
    { speaker_id: 'sp-1' },
    { speaker_id: 'sp-2' },
    ['Transcript · Người nói', 'Lan', 'Minh'],
  ],
  [
    { entity_type: 'segment', field: 'text' },
    'áp lốt',
    'upload',
    ['Transcript · Nội dung', 'áp lốt', 'upload'],
  ],
  [
    { entity_type: 'summary' },
    { content },
    { content: { ...content, decisions: [{ text: 'Lùi DOCX' }] } },
    ['Tóm tắt · Quyết định', 'Không có', '• Lùi DOCX'],
  ],
] as const)(
  'describes %j in words',
  (edit, before, after, [title, old, value]) => {
    expect(describe({ ...edit, before, after })).toMatchObject({
      title,
      before: old,
      after: value,
    })
  },
)

it('still shows the values of old records whose before equals after', () => {
  expect(
    describe({ entity_type: 'action_item', before: task, after: task }),
  ).toMatchObject({
    title: 'Công việc · Cập nhật',
    before: 'Không ghi lại được giá trị cũ',
    after: 'Nội dung: Gửi email\nTrạng thái: Chưa hoàn thành',
  })
})
