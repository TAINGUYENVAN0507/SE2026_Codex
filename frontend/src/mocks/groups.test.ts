import { setupServer } from 'msw/node'
import { beforeAll, afterAll, afterEach, expect, it } from 'vitest'
import { groupHandlers, resetMockGroups } from './groups'
import {
  listGroups,
  createGroup,
  getGroup,
  renameGroup,
  deleteGroup,
  addGroupMember,
  removeGroupMember,
  listShares,
  shareMeeting,
  revokeShare,
} from '../api/client'
import fixture from '../../../contracts/fixtures/api/group_detail.json'
import meeting from '../../../contracts/fixtures/api/meeting_processing.json'
const server = setupServer(...groupHandlers)
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterAll(() => server.close())
afterEach(() => {
  server.resetHandlers()
  resetMockGroups()
})
it('FE-21: creates, renames, lists and deletes a group through the typed API', async () => {
  const g = await createGroup('Nhóm thử')
  expect((await listGroups()).items.some((v) => v.id === g.id)).toBe(true)
  await renameGroup(g.id, 'Đã đổi tên')
  expect((await getGroup(g.id)).name).toBe('Đã đổi tên')
  await deleteGroup(g.id)
  await expect(getGroup(g.id)).rejects.toMatchObject({
    code: 'GROUP_NOT_FOUND',
  })
})
it('FE-21: adds members by email and reports duplicate and missing accounts', async () => {
  const g = await createGroup('Nhóm mới')
  await addGroupMember(g.id, 'LAN@EXAMPLE.COM')
  expect((await getGroup(g.id)).members).toHaveLength(2)
  await expect(addGroupMember(g.id, 'lan@example.com')).rejects.toMatchObject({
    code: 'ALREADY_GROUP_MEMBER',
  })
  await expect(
    addGroupMember(g.id, 'missing@example.com'),
  ).rejects.toMatchObject({ code: 'USER_NOT_FOUND' })
  await removeGroupMember(g.id, fixture.members[1].user_id)
  expect((await getGroup(g.id)).members).toHaveLength(1)
})
it('FE-21: sharing the same target twice is idempotent and can be revoked', async () => {
  const g = await createGroup('Nhóm nhận')
  const a = await shareMeeting(meeting.id, { group_id: g.id })
  const b = await shareMeeting(meeting.id, { group_id: g.id })
  expect(a.id).toBe(b.id)
  expect(
    (await listShares(meeting.id)).items.filter((s) => s.group?.id === g.id),
  ).toHaveLength(1)
  await revokeShare(meeting.id, a.id)
  expect((await listShares(meeting.id)).items.some((s) => s.id === a.id)).toBe(
    false,
  )
})
it('FE-21: a group member cannot rename another owner’s group', async () => {
  const g = (await listGroups()).items.find((v) => !v.is_owner)!
  await expect(renameGroup(g.id, 'Cấm đổi')).rejects.toMatchObject({
    status: 403,
  })
})
