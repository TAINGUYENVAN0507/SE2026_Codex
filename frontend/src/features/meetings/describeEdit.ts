import type { components } from '../../api/schema'
import { formatDate } from './model'

export type Edit = components['schemas']['EditEventOut']
type Speakers = { id: string; display_name: string }[]
type Values = Map<string, string>

export const ENTITY_NAMES: Record<string, string> = {
  segment: 'Transcript',
  speaker: 'Người nói',
  summary: 'Tóm tắt',
  action_item: 'Công việc',
  meeting: 'Cuộc họp',
}
// Cũng là thứ tự hiển thị.
const FIELD_NAMES: Record<string, string> = {
  title: 'Tên cuộc họp',
  text: 'Nội dung',
  speaker_id: 'Người nói',
  display_name: 'Tên',
  description: 'Nội dung',
  status: 'Trạng thái',
  assignee_name: 'Người nhận',
  due_date: 'Hạn',
  overview: 'Tổng quan',
  key_points: 'Ý chính',
  decisions: 'Quyết định',
}
const EMPTY = 'Không có'

function textOf(key: string, value: unknown, speakers: Speakers): string {
  if (Array.isArray(value))
    return value.map((item) => `• ${item?.text ?? item}`).join('\n') || EMPTY
  if (value === null || value === undefined || value === '') return EMPTY
  if (key === 'status')
    return value === 'done' ? 'Đã hoàn thành' : 'Chưa hoàn thành'
  if (key === 'due_date') return formatDate(String(value))
  if (key === 'speaker_id')
    return speakers.find((s) => s.id === value)?.display_name ?? 'Người khác'
  return String(value)
}

// Trường không có tên ở trên (id nội bộ, mốc xóa) không có nghĩa với người đọc nên bỏ qua.
function valuesOf(edit: Edit, value: unknown, speakers: Speakers): Values {
  if (value === null || value === undefined) return new Map()
  if (typeof value !== 'object')
    return new Map([[FIELD_NAMES[edit.field ?? ''] ?? '', String(value)]])
  const fields = ('content' in value ? (value.content ?? {}) : value) as Record<
    string,
    unknown
  >
  return new Map(
    Object.entries(FIELD_NAMES)
      .filter(([key]) => key in fields)
      .map(([key, name]) => [name, textOf(key, fields[key], speakers)]),
  )
}

/** Một dòng lịch sử bằng chữ người đọc hiểu, chỉ gồm phần đã đổi. */
export function describeEdit(edit: Edit, speakers: Speakers = []) {
  const before = valuesOf(edit, edit.before, speakers)
  const after = valuesOf(edit, edit.after, speakers)
  const entity = ENTITY_NAMES[edit.entity_type] ?? edit.entity_type
  const lines = (values: Values, names: string[]) =>
    names.map((name) => `${name}: ${values.get(name) ?? EMPTY}`).join('\n')
  const filled = (values: Values) =>
    [...values.keys()].filter((name) => values.get(name) !== EMPTY)

  if (edit.action === 'create')
    return {
      title: `${entity} · Thêm`,
      before: EMPTY,
      after: lines(after, filled(after)),
    }
  if (edit.action === 'delete')
    return {
      title: `${entity} · Xóa`,
      before: lines(before, filled(before)),
      after: 'Đã xóa',
    }

  const names = [...new Set([...before.keys(), ...after.keys()])]
  const changed = names.filter((name) => before.get(name) !== after.get(name))
  // Đổi hạn hay người nhận thì phải nói đó là của việc nào.
  const subject = changed.includes('Nội dung')
    ? undefined
    : after.get('Nội dung')
  if (changed.length === 1)
    return {
      title: `${entity} · ${changed[0]}`,
      subject,
      before: before.get(changed[0]) ?? EMPTY,
      after: after.get(changed[0]) ?? EMPTY,
    }
  if (changed.length === 0)
    // Bản ghi công việc trước 25/12/2026 lưu giá trị mới vào cả hai bên.
    return {
      title: `${entity} · Cập nhật`,
      before: 'Không ghi lại được giá trị cũ',
      after: lines(after, filled(after)),
    }
  return {
    title: `${entity} · Cập nhật`,
    subject,
    before: lines(before, changed),
    after: lines(after, changed),
  }
}
