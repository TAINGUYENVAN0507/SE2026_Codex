import type { ChatMessage } from '../../api/client'
export interface MessageWindow {
  items: ChatMessage[]
  hasOlder: boolean
}
export const MESSAGE_PAGE_SIZE = 50
export function mergeMessages(...pages: ChatMessage[][]) {
  const map = new Map<string, ChatMessage>()
  for (const page of pages)
    for (const message of page) map.set(message.id, message)
  return [...map.values()].sort((a, b) => a.seq - b.seq)
}
