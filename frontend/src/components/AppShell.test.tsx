import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { usesMockApi } from '../api/mockMode'
import { AppShell } from './AppShell'

afterEach(() => {
  cleanup()
  vi.unstubAllEnvs()
})

function renderShell() {
  render(
    <MemoryRouter initialEntries={['/meetings']}>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/meetings" element={<h1>Cuộc họp</h1>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
}

describe('dải "Bản xem thử"', () => {
  it('hiện khi frontend dùng API mô phỏng', () => {
    vi.stubEnv('VITE_API_MOCK', '1')
    renderShell()
    expect(
      screen.getByRole('region', { name: 'Thông báo bản xem thử' }),
    ).toHaveTextContent('API mô phỏng bằng dữ liệu mẫu')
  })

  it('không hiện khi frontend gọi API thật', () => {
    vi.stubEnv('VITE_API_MOCK', '0')
    renderShell()
    expect(
      screen.getByRole('heading', { name: 'Cuộc họp' }),
    ).toBeInTheDocument()
    expect(
      screen.queryByRole('region', { name: 'Thông báo bản xem thử' }),
    ).not.toBeInTheDocument()
  })
})

describe('usesMockApi', () => {
  it.each([
    [{ DEV: true }, true],
    [{ DEV: true, VITE_API_MOCK: '1' }, true],
    [{ DEV: true, VITE_API_MOCK: '0' }, false],
    [{ DEV: false }, false],
    [{ DEV: false, VITE_API_MOCK: '1' }, false],
  ])('%o -> %s', (env, expected) => {
    expect(usesMockApi(env)).toBe(expected)
  })
})
