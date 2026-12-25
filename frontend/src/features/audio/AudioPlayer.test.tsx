import { createRef } from 'react'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { AudioPlayer, type PlayerHandle } from './AudioPlayer'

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

it.each(['durationchange', 'seeked'] as const)(
  'preserves an evidence seek while a WebM duration is resolved through %s',
  (event) => {
    vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
    const ref = createRef<PlayerHandle>()
    const onPosition = vi.fn()
    const view = render(
      <AudioPlayer
        ref={ref}
        src="/recorded.webm"
        duration={60}
        onPosition={onPosition}
        onFile={vi.fn()}
      />,
    )
    const audio = view.container.querySelector('audio')!
    let duration = Number.POSITIVE_INFINITY
    Object.defineProperty(audio, 'duration', {
      configurable: true,
      get: () => duration,
    })
    act(() => ref.current!.seek(12))
    fireEvent.loadedMetadata(audio)
    duration = 37.32
    if (event === 'durationchange') fireEvent.durationChange(audio)
    else fireEvent.seeked(audio)
    expect(audio.currentTime).toBe(12)
    expect(screen.getByLabelText('Tua bản ghi')).toHaveValue('12')
    expect(onPosition).toHaveBeenLastCalledWith(12)
  },
)

it('keeps a seek made during a duration probe and clamps it to the measured end', () => {
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
  const ref = createRef<PlayerHandle>()
  const view = render(
    <AudioPlayer
      ref={ref}
      src="/recorded.webm"
      duration={300}
      onPosition={vi.fn()}
      onFile={vi.fn()}
    />,
  )
  const audio = view.container.querySelector('audio')!
  let duration = Number.POSITIVE_INFINITY
  Object.defineProperty(audio, 'duration', {
    configurable: true,
    get: () => duration,
  })
  Object.defineProperty(audio, 'readyState', { configurable: true, value: 1 })
  fireEvent.loadedMetadata(audio)
  act(() => ref.current!.seek(200))
  duration = 37.32
  fireEvent.durationChange(audio)
  expect(audio.currentTime).toBe(37.32)
  expect(screen.getByLabelText('Tua bản ghi')).toHaveValue('37.32')
})

it('applies a pending seek to the fallback when the WebM probe cannot measure a duration', () => {
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
  const ref = createRef<PlayerHandle>()
  const view = render(
    <AudioPlayer
      ref={ref}
      src="/recorded.webm"
      duration={60}
      onPosition={vi.fn()}
      onFile={vi.fn()}
    />,
  )
  const audio = view.container.querySelector('audio')!
  Object.defineProperty(audio, 'duration', {
    configurable: true,
    value: Number.POSITIVE_INFINITY,
  })
  act(() => ref.current!.seek(12))
  fireEvent.loadedMetadata(audio)
  fireEvent.seeked(audio)
  expect(audio.currentTime).toBe(12)
  expect(screen.queryByRole('alert')).toBeNull()
})

it('does not keep the new source in probing mode after the previous source was replaced', () => {
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
  const onPosition = vi.fn()
  const props = { duration: 60, onPosition, onFile: vi.fn() }
  const view = render(<AudioPlayer {...props} src="/old.webm" />)
  const audio = view.container.querySelector('audio')!
  Object.defineProperty(audio, 'duration', {
    configurable: true,
    value: Number.POSITIVE_INFINITY,
  })
  fireEvent.loadedMetadata(audio)
  view.rerender(<AudioPlayer {...props} src="/new.wav" />)
  Object.defineProperty(audio, 'duration', { configurable: true, value: 30 })
  fireEvent.loadedMetadata(audio)
  audio.currentTime = 9
  fireEvent.timeUpdate(audio)
  expect(onPosition).toHaveBeenLastCalledWith(9)
})

it('names the speaker only while somebody is speaking', () => {
  const props = {
    src: '/api/v1/meetings/m1/audio',
    duration: 60,
    onPosition: vi.fn(),
    onFile: vi.fn(),
  }
  const { container, rerender } = render(<AudioPlayer {...props} />)
  const label = container.querySelector('.current-speaker')
  // Mốc 00:00 thường là khoảng lặng trước câu đầu tiên, không phải "chưa xác định được ai".
  expect(label).toBeEmptyDOMElement()
  rerender(<AudioPlayer {...props} speaker="Người nói 1" />)
  expect(label).toHaveTextContent('Người nói 1')
})
