import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { AudioPlayer } from './AudioPlayer'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

// Chrome ghi WebM bằng MediaRecorder không có thời lượng trong header: `duration` là
// Infinity tới khi trình duyệt đọc tới cuối file.
function webmWithoutDuration(audio: HTMLAudioElement, real: number) {
  let duration = Number.POSITIVE_INFINITY
  let time = 0
  Object.defineProperty(audio, 'duration', {
    configurable: true,
    get: () => duration,
  })
  Object.defineProperty(audio, 'currentTime', {
    configurable: true,
    get: () => time,
    set: (value: number) => {
      time = value
      if (value > real) {
        duration = real
        time = real
        fireEvent.durationChange(audio)
      }
    },
  })
  return () => time
}

it('resolves the length of a browser recording whose header has no duration', () => {
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
  render(
    <AudioPlayer
      src="/api/v1/meetings/m1/audio"
      duration={0}
      onPosition={vi.fn()}
      onFile={vi.fn()}
    />,
  )
  const audio = document.querySelector('audio')!
  const currentTime = webmWithoutDuration(audio, 37.32)

  fireEvent.loadedMetadata(audio)

  expect(screen.queryByRole('alert')).toBeNull()
  expect(screen.getByLabelText('Tua bản ghi')).toHaveAttribute('max', '37.32')
  expect(currentTime()).toBe(0)
})

it('reports an unreadable file when seeking to the end still gives no duration', () => {
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
  render(
    <AudioPlayer
      src="/api/v1/meetings/m1/audio"
      duration={0}
      onPosition={vi.fn()}
      onFile={vi.fn()}
    />,
  )
  const audio = document.querySelector('audio')!
  Object.defineProperty(audio, 'duration', {
    configurable: true,
    value: Number.POSITIVE_INFINITY,
  })

  fireEvent.loadedMetadata(audio)
  fireEvent.seeked(audio)

  expect(screen.getByRole('alert')).toHaveTextContent(
    'Không đọc được thời lượng audio',
  )
})

it('takes the duration from seeked when the browser skips durationchange', () => {
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
  render(
    <AudioPlayer
      src="/api/v1/meetings/m1/audio"
      duration={0}
      onPosition={vi.fn()}
      onFile={vi.fn()}
    />,
  )
  const audio = document.querySelector('audio')!
  let duration = Number.POSITIVE_INFINITY
  Object.defineProperty(audio, 'duration', {
    configurable: true,
    get: () => duration,
  })

  fireEvent.loadedMetadata(audio)
  duration = 12.5
  fireEvent.seeked(audio)

  expect(screen.queryByRole('alert')).toBeNull()
  expect(screen.getByLabelText('Tua bản ghi')).toHaveAttribute('max', '12.5')
})
