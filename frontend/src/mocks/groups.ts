import { http, HttpResponse } from 'msw'
import groupList from '../../../contracts/fixtures/api/group_list.json'
import groupDetail from '../../../contracts/fixtures/api/group_detail.json'
import sharesFixture from '../../../contracts/fixtures/api/meeting_shares.json'
import userMe from '../../../contracts/fixtures/api/user_me.json'
import meetingFixture from '../../../contracts/fixtures/api/meeting_processing.json'
import type { GroupDetail, MeetingShare } from '../api/client'

const me = userMe.user
const groups = new Map<string, GroupDetail>()
const shares = new Map<string, MeetingShare[]>()
export function resetMockGroups() {
  groups.clear()
  shares.clear()
  groups.set(groupDetail.id, structuredClone(groupDetail))
  const other = groupList.items[1]
  groups.set(other.id, {
    ...other,
    members: groupDetail.members
      .slice(0, 2)
      .map((m) => ({ ...m, is_owner: m.user_id !== me.id })),
  })
  shares.set(
    meetingFixture.id,
    structuredClone(sharesFixture.items) as MeetingShare[],
  )
}
resetMockGroups()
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
function own(id: string) {
  const g = groups.get(id)
  return g?.members.some((m) => m.user_id === me.id) ? g : undefined
}
function data(g: GroupDetail): GroupDetail {
  return {
    ...g,
    member_count: g.members.length,
    is_owner: g.members.some((m) => m.user_id === me.id && m.is_owner),
  }
}
function target(email: string) {
  return groupDetail.members.find(
    (m) => m.email.toLowerCase() === email.trim().toLowerCase(),
  )
}
function ownerMeeting(id: string) {
  return id === meetingFixture.id
}
export const groupHandlers = [
  http.get('*/api/v1/groups', () =>
    HttpResponse.json({
      items: [...groups.keys()].flatMap((id) => {
        const g = own(id)
        return g ? [data(g)] : []
      }),
    }),
  ),
  http.post('*/api/v1/groups', async ({ request }) => {
    const { name } = (await request.json()) as { name: string }
    if (!name?.trim() || name.trim().length > 100)
      return error('VALIDATION_ERROR', 422)
    const g: GroupDetail = {
      id: crypto.randomUUID(),
      name: name.trim(),
      member_count: 1,
      is_owner: true,
      created_at: new Date().toISOString(),
      members: [
        {
          user_id: me.id,
          email: me.email,
          display_name: me.display_name,
          is_owner: true,
          joined_at: new Date().toISOString(),
        },
      ],
    }
    groups.set(g.id, g)
    return HttpResponse.json(g, { status: 201 })
  }),
  http.get('*/api/v1/groups/:groupId', ({ params }) => {
    const g = own(String(params.groupId))
    return g ? HttpResponse.json(data(g)) : error('GROUP_NOT_FOUND', 404)
  }),
  http.patch('*/api/v1/groups/:groupId', async ({ params, request }) => {
    const g = own(String(params.groupId))
    if (!g) return error('GROUP_NOT_FOUND', 404)
    if (!data(g).is_owner) return error('FORBIDDEN', 403)
    const { name } = (await request.json()) as { name: string }
    if (!name?.trim() || name.trim().length > 100)
      return error('VALIDATION_ERROR', 422)
    g.name = name.trim()
    return HttpResponse.json(data(g))
  }),
  http.delete('*/api/v1/groups/:groupId', ({ params }) => {
    const id = String(params.groupId),
      g = own(id)
    if (!g) return error('GROUP_NOT_FOUND', 404)
    if (!data(g).is_owner) return error('FORBIDDEN', 403)
    groups.delete(id)
    for (const [meetingId, items] of shares)
      shares.set(
        meetingId,
        items.filter((s) => s.group?.id !== id),
      )
    return new HttpResponse(null, { status: 204 })
  }),
  http.post('*/api/v1/groups/:groupId/members', async ({ params, request }) => {
    const g = own(String(params.groupId))
    if (!g) return error('GROUP_NOT_FOUND', 404)
    if (!data(g).is_owner) return error('FORBIDDEN', 403)
    const { email } = (await request.json()) as { email: string }
    const member = target(email)
    if (!member) return error('USER_NOT_FOUND', 404)
    if (g.members.some((m) => m.user_id === member.user_id))
      return error('ALREADY_GROUP_MEMBER', 409)
    if (g.members.length >= 50) return error('GROUP_FULL', 409)
    const added = {
      ...member,
      is_owner: false,
      joined_at: new Date().toISOString(),
    }
    g.members.push(added)
    return HttpResponse.json(added, { status: 201 })
  }),
  http.delete('*/api/v1/groups/:groupId/members/:userId', ({ params }) => {
    const g = own(String(params.groupId)),
      userId = String(params.userId)
    if (!g) return error('GROUP_NOT_FOUND', 404)
    if (!data(g).is_owner && userId !== me.id) return error('FORBIDDEN', 403)
    const removed = g.members.find((m) => m.user_id === userId)
    if (!removed) return error('USER_NOT_FOUND', 404)
    g.members = g.members.filter((m) => m.user_id !== userId)
    if (!g.members.length) groups.delete(g.id)
    else if (removed.is_owner) g.members[0].is_owner = true
    return new HttpResponse(null, { status: 204 })
  }),
  http.get('*/api/v1/meetings/:meetingId/shares', ({ params }) => {
    const id = String(params.meetingId)
    return ownerMeeting(id)
      ? HttpResponse.json({ items: shares.get(id) ?? [] })
      : error('FORBIDDEN', 403)
  }),
  http.post(
    '*/api/v1/meetings/:meetingId/shares',
    async ({ params, request }) => {
      const id = String(params.meetingId)
      if (!ownerMeeting(id)) return error('FORBIDDEN', 403)
      const body = (await request.json()) as {
        group_id?: string
        email?: string
      }
      if (Boolean(body.group_id) === Boolean(body.email))
        return error('VALIDATION_ERROR', 422)
      const group = body.group_id ? own(body.group_id) : undefined,
        user = body.email ? target(body.email) : undefined
      if (body.group_id && !group) return error('GROUP_NOT_FOUND', 404)
      if (body.email && !user) return error('USER_NOT_FOUND', 404)
      if (user?.user_id === me.id) return error('CANNOT_TARGET_SELF', 422)
      const items = shares.get(id) ?? []
      const old = items.find((s) =>
        group ? s.group?.id === group.id : s.user?.id === user?.user_id,
      )
      if (old) return HttpResponse.json(old)
      const added: MeetingShare = {
        id: crypto.randomUUID(),
        kind: group ? 'group' : 'user',
        group: group ? { id: group.id, name: group.name } : null,
        user: user
          ? {
              id: user.user_id,
              display_name: user.display_name,
              email: user.email,
            }
          : null,
        created_at: new Date().toISOString(),
      }
      shares.set(id, [added, ...items])
      return HttpResponse.json(added, { status: 201 })
    },
  ),
  http.delete('*/api/v1/meetings/:meetingId/shares/:shareId', ({ params }) => {
    const id = String(params.meetingId)
    if (!ownerMeeting(id)) return error('FORBIDDEN', 403)
    const items = shares.get(id) ?? []
    if (!items.some((s) => s.id === params.shareId))
      return error('SHARE_NOT_FOUND', 404)
    shares.set(
      id,
      items.filter((s) => s.id !== params.shareId),
    )
    return new HttpResponse(null, { status: 204 })
  }),
]

// Chỉ dùng trong MSW để hội thoại nhóm đi theo vòng đời nhóm hiện tại.
export function listMockGroups() {
  return [...groups.keys()].flatMap((id) => {
    const g = own(id)
    return g ? [data(g)] : []
  })
}
