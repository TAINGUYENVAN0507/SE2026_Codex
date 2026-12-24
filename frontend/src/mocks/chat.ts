import { http, HttpResponse } from 'msw'
import conversations from '../../../contracts/fixtures/api/conversation_list.json'
import messages from '../../../contracts/fixtures/api/conversation_messages.json'
import userMe from '../../../contracts/fixtures/api/user_me.json'
import meeting from '../../../contracts/fixtures/api/meeting_processing.json'
import type {
  ConversationData,
  ChatMessage,
  ChatMessageCreate,
} from '../api/client'
import { listMockGroups } from './groups'
const rows = new Map<string, ConversationData>()
const threads = new Map<string, ChatMessage[]>()
const sent = new Map<string, ChatMessage>()
export function resetMockChat() {
  rows.clear()
  threads.clear()
  sent.clear()
  for (const c of conversations.items) {
    rows.set(c.id, structuredClone(c) as ConversationData)
    threads.set(
      c.id,
      c.kind === 'direct'
        ? (structuredClone(messages.items) as ChatMessage[])
        : c.last_message
          ? [structuredClone(c.last_message) as ChatMessage]
          : [],
    )
  }
}
resetMockChat()
function error(code: string, status: number) {
  return HttpResponse.json(
    {
      error: {
        code,
        message: 'Dữ liệu mô phỏng.',
        details: null,
        request_id: null,
      },
    },
    { status },
  )
}
function syncGroups() {
  const groups = listMockGroups()
  for (const [id, c] of rows)
    if (c.group_id && !groups.some((g) => g.id === c.group_id)) {
      rows.delete(id)
      threads.delete(id)
    }
  for (const g of groups) {
    const existing = [...rows.values()].find((c) => c.group_id === g.id)
    if (existing) {
      existing.title = g.name
      continue
    }
    const c: ConversationData = {
      id: crypto.randomUUID(),
      kind: 'group',
      title: g.name,
      group_id: g.id,
      other_user: null,
      last_message: null,
      last_message_at: null,
      unread_count: 0,
    }
    rows.set(c.id, c)
    threads.set(c.id, [])
  }
}
export const chatHandlers = [
  http.get('*/api/v1/conversations', () => {
    syncGroups()
    return HttpResponse.json({
      items: [...rows.values()].sort((a, b) =>
        (b.last_message_at || '').localeCompare(a.last_message_at || ''),
      ),
    })
  }),
  http.post('*/api/v1/conversations', async ({ request }) => {
    const { email } = (await request.json()) as { email: string }
    const address = email.trim().toLowerCase()
    if (address === userMe.user.email) return error('CANNOT_TARGET_SELF', 422)
    const target = conversations.items.find(
      (c) => c.other_user?.email.toLowerCase() === address,
    )?.other_user
    if (!target) return error('USER_NOT_FOUND', 404)
    const existing = [...rows.values()].find(
      (c) => c.other_user?.id === target.id,
    )
    if (existing) return HttpResponse.json(existing)
    const c: ConversationData = {
      id: crypto.randomUUID(),
      kind: 'direct',
      title: target.display_name,
      group_id: null,
      other_user: target,
      last_message: null,
      last_message_at: null,
      unread_count: 0,
    }
    rows.set(c.id, c)
    threads.set(c.id, [])
    return HttpResponse.json(c, { status: 201 })
  }),
  http.get('*/api/v1/conversations/:id/messages', ({ params, request }) => {
    syncGroups()
    if (!rows.has(String(params.id)))
      return error('CONVERSATION_NOT_FOUND', 404)
    const url = new URL(request.url),
      after = url.searchParams.get('after'),
      before = url.searchParams.get('before'),
      limit = Number(url.searchParams.get('limit') || 50)
    if (after !== null && before !== null) return error('VALIDATION_ERROR', 422)
    let items = threads.get(String(params.id)) || []
    if (after !== null)
      items = items.filter((m) => m.seq > Number(after)).slice(0, limit)
    else
      items = items
        .filter((m) => before === null || m.seq < Number(before))
        .slice(-limit)
    return HttpResponse.json({ items })
  }),
  http.post(
    '*/api/v1/conversations/:id/messages',
    async ({ params, request }) => {
      syncGroups()
      const id = String(params.id),
        c = rows.get(id)
      if (!c) return error('CONVERSATION_NOT_FOUND', 404)
      const body = (await request.json()) as ChatMessageCreate,
        key = id + ':' + body.client_message_id
      if (sent.has(key)) return HttpResponse.json(sent.get(key))
      if (
        (!body.body?.trim() && !body.meeting_id) ||
        (body.body && body.meeting_id) ||
        (body.body && Array.from(body.body).length > 2000)
      )
        return error('VALIDATION_ERROR', 422)
      const items = threads.get(id) || []
      const item: ChatMessage = {
        id: crypto.randomUUID(),
        seq: (items.at(-1)?.seq || 0) + 1,
        kind: body.meeting_id ? 'meeting' : 'text',
        sender: { id: userMe.user.id, display_name: userMe.user.display_name },
        body: body.body || null,
        meeting: body.meeting_id
          ? {
              available: true,
              id: body.meeting_id,
              title: meeting.title,
              meeting_date: meeting.meeting_date,
              status: meeting.status as 'processing',
            }
          : null,
        created_at: new Date().toISOString(),
      }
      items.push(item)
      threads.set(id, items)
      sent.set(key, item)
      c.last_message = item
      c.last_message_at = item.created_at
      return HttpResponse.json(item, { status: 201 })
    },
  ),
  http.put('*/api/v1/conversations/:id/read', async ({ params }) => {
    const c = rows.get(String(params.id))
    if (!c) return error('CONVERSATION_NOT_FOUND', 404)
    c.unread_count = 0
    return new HttpResponse(null, { status: 204 })
  }),
]
