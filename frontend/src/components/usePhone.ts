import { useSyncExternalStore } from 'react'

const query = '(max-width: 760px)'
function subscribe(notify: () => void) {
  const screen = window.matchMedia?.(query)
  screen?.addEventListener('change', notify)
  return () => screen?.removeEventListener('change', notify)
}

export function usePhone() {
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia?.(query).matches ?? false,
  )
}
