import { useSyncExternalStore } from 'react'

const eventName = 'bienban-preferences'
const system = '(prefers-color-scheme: dark)'
function subscribe(notify: () => void) {
  const media = window.matchMedia?.(system)
  media?.addEventListener('change', notify)
  window.addEventListener(eventName, notify)
  window.addEventListener('storage', notify)
  return () => {
    media?.removeEventListener('change', notify)
    window.removeEventListener(eventName, notify)
    window.removeEventListener('storage', notify)
  }
}
type Preference = 'dark' | 'alerts'
const fallback: Partial<Record<Preference, boolean>> = {}
function read(key: Preference) {
  if (fallback[key] !== undefined) return fallback[key]
  try {
    const value = localStorage.getItem('bienban.' + key)
    if (value !== null) return value === 'true'
  } catch {
    /* WebView có thể chặn lưu trữ. */
  }
  return key === 'alerts' || !!window.matchMedia?.(system).matches
}
export function usePhonePreference(key: Preference) {
  const value = useSyncExternalStore(subscribe, () => read(key))
  return [
    value,
    () => {
      try {
        localStorage.setItem('bienban.' + key, String(!value))
        delete fallback[key]
      } catch {
        fallback[key] = !value
      }
      window.dispatchEvent(new Event(eventName))
    },
  ] as const
}
