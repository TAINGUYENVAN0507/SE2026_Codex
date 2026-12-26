import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { usePhonePreference } from './phonePreferences'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  localStorage.removeItem('bienban.dark')
  localStorage.removeItem('bienban.alerts')
})

it('FE-23: theo chế độ hệ thống đến khi người dùng chọn, lưu lựa chọn khi mở lại', () => {
  const media = Object.assign(new EventTarget(), { matches: false })
  vi.stubGlobal('matchMedia', () => media)
  const theme = renderHook(() => usePhonePreference('dark'))
  expect(theme.result.current[0]).toBe(false)
  act(() => {
    media.matches = true
    media.dispatchEvent(new Event('change'))
  })
  expect(theme.result.current[0]).toBe(true)
  act(() => theme.result.current[1]())
  expect(theme.result.current[0]).toBe(false)
  theme.unmount()
  expect(renderHook(() => usePhonePreference('dark')).result.current[0]).toBe(
    false,
  )
})

it('FE-23: đồng bộ số tin chưa đọc trong phiên khi WebView chặn lưu trữ', () => {
  const denied = () => {
    throw new DOMException('Không được phép', 'SecurityError')
  }
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(denied)
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(denied)
  const settings = renderHook(() => usePhonePreference('alerts'))
  const navigation = renderHook(() => usePhonePreference('alerts'))
  expect(navigation.result.current[0]).toBe(true)
  act(() => settings.result.current[1]())
  expect(navigation.result.current[0]).toBe(false)
  vi.restoreAllMocks()
  act(() => settings.result.current[1]())
  expect(navigation.result.current[0]).toBe(true)
  expect(localStorage.getItem('bienban.alerts')).toBe('true')
})
