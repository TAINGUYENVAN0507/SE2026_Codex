import { useCallback, useEffect, useRef, useState, type RefObject } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { markConversationRead } from '../../api/client'
import { groupError } from '../groups/feedback'
import { usePageVisible } from './usePageVisible'
export function useReadMarker({
  id,
  seq,
  following,
  region,
  enabled,
  revision,
}: {
  id: string
  seq: number
  following: boolean
  region: RefObject<HTMLDivElement | null>
  enabled: boolean
  revision: unknown
}) {
  const visible = usePageVisible(),
    client = useQueryClient(),
    marked = useRef(0),
    active = useRef(new Set<AbortController>()),
    alive = useRef(true)
  const [error, setError] = useState('')
  useEffect(() => {
    const controllers = active.current
    alive.current = true
    return () => {
      alive.current = false
      marked.current = 0
      for (const controller of controllers) controller.abort()
      controllers.clear()
    }
  }, [])
  const mark = useCallback(async () => {
    if (!enabled || !visible || !following || seq <= marked.current || seq <= 0)
      return
    const element = region.current,
      last = element
        ?.querySelectorAll<HTMLElement>('[data-message-id]')
        .item((element?.querySelectorAll('[data-message-id]').length || 0) - 1)
    if (!element || !last) return
    const viewport = element.getBoundingClientRect(),
      bounds = last.getBoundingClientRect()
    if (
      viewport.height <= 0 ||
      bounds.bottom <= viewport.top ||
      bounds.top >= viewport.bottom
    )
      return
    const previous = marked.current,
      controller = new AbortController()
    marked.current = seq
    active.current.add(controller)
    try {
      await markConversationRead(id, seq, controller.signal)
      if (alive.current && !controller.signal.aborted) {
        setError('')
        void client.invalidateQueries({ queryKey: ['conversations'] })
      }
    } catch (cause) {
      if (!alive.current || controller.signal.aborted) return
      if (marked.current === seq) marked.current = previous
      setError(groupError(cause))
    } finally {
      active.current.delete(controller)
    }
  }, [client, enabled, following, id, region, seq, visible])
  useEffect(() => {
    // Đo vùng nhìn ở frame kế tiếp, sau khi khung chat đã áp vị trí cuộn.
    const frame = window.requestAnimationFrame(() => void mark())
    return () => window.cancelAnimationFrame(frame)
  }, [mark, revision])
  return { error, retry: () => void mark() }
}
