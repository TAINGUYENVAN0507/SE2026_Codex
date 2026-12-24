import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppSection } from './AppSection'
import { installFakeApp } from '../../test/fakeApp'

afterEach(() => vi.unstubAllGlobals())

describe('mục Ứng dụng trong Cài đặt', () => {
  it('không hiện trên trình duyệt', () => {
    const { container } = render(<AppSection />)
    expect(container).toBeEmptyDOMElement()
  })

  it('hiện địa chỉ máy chủ và cho đổi', async () => {
    const calls = installFakeApp({
      'MeetingApp.info': () => ({
        platform: 'android',
        version: '1.0',
        server_url: 'http://192.168.1.5:5173',
      }),
      'MeetingApp.clearServer': () => undefined,
    })
    render(<AppSection />)
    expect(await screen.findByText('http://192.168.1.5:5173')).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Đổi máy chủ' }))
    expect(calls.at(-1)?.[0]).toBe('MeetingApp.clearServer')
  })
})
