import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, expect, it } from 'vitest'
import { chatHandlers, resetMockChat } from './chat'
import {
  createConversation,
  listConversations,
  listConversationMessages,
  sendConversationMessage,
  markConversationRead,
} from '../api/client'
import fixture from '../../../contracts/fixtures/api/conversation_list.json'
const server = setupServer(...chatHandlers)
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterAll(() => server.close())
afterEach(() => resetMockChat())
it('FE-22: accepts an existing conversation response and reports missing/self email', async () => {
  const row = await createConversation('LAN@EXAMPLE.COM')
  expect(row.id).toBe(fixture.items[0].id)
  await expect(createConversation('missing@example.com')).rejects.toMatchObject(
    { code: 'USER_NOT_FOUND' },
  )
  await expect(createConversation('user@example.com')).rejects.toMatchObject({
    code: 'CANNOT_TARGET_SELF',
  })
})
it('FE-22: reads ordered messages, accepts repeated client IDs and marks read', async () => {
  const id = fixture.items[0].id
  expect(
    (await listConversationMessages(id, { after: 1, limit: 2 })).items.map(
      (m) => m.seq,
    ),
  ).toEqual([2, 3])
  expect(
    (await listConversationMessages(id, { before: 3 })).items.map((m) => m.seq),
  ).toEqual([1, 2])
  const body = {
    client_message_id: 'ef26909d-8b12-47c3-8be4-000000000001',
    body: 'Tin thử tổng hợp',
  }
  const first = await sendConversationMessage(id, body),
    again = await sendConversationMessage(id, body)
  expect(first.id).toBe(again.id)
  expect((await listConversationMessages(id, { after: 5 })).items).toHaveLength(
    1,
  )
  await markConversationRead(id, first.seq)
  expect(
    (await listConversations()).items.find((c) => c.id === id)?.unread_count,
  ).toBe(0)
})
