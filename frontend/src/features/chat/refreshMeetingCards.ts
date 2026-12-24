import { listConversationMessages, type ChatMessage } from '../../api/client'
const CARD_REFRESH_WINDOW = 100
export async function refreshMeetingCards(
  id: string,
  items: ChatMessage[],
  signal?: AbortSignal,
) {
  let updated = items
  for (let i = 0; i < items.length; i += CARD_REFRESH_WINDOW) {
    const block = items.slice(i, i + CARD_REFRESH_WINDOW)
    if (!block.some((m) => m.kind === 'meeting')) continue
    const first = block[0].seq,
      last = block.at(-1)!.seq
    const response = await listConversationMessages(
      id,
      { after: first - 1, limit: CARD_REFRESH_WINDOW },
      signal,
    )
    const current = new Map(response.items.map((m) => [m.id, m]))
    updated = updated.flatMap((m) =>
      m.seq < first || m.seq > last
        ? [m]
        : current.has(m.id)
          ? [current.get(m.id)!]
          : [],
    )
  }
  return updated
}
