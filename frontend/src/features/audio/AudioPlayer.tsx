import { Wave, SymbolIcon } from '../../components/PhoneUI'
import { usePhone } from '../../components/usePhone'
import {
  forwardRef,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { PauseIcon } from '@phosphor-icons/react/dist/csr/Pause'
import { PlayIcon } from '@phosphor-icons/react/dist/csr/Play'
import { SpeakerHighIcon } from '@phosphor-icons/react/dist/csr/SpeakerHigh'
import { SpeakerSlashIcon } from '@phosphor-icons/react/dist/csr/SpeakerSlash'
import { SkipBackIcon } from '@phosphor-icons/react/dist/csr/SkipBack'
import { SkipForwardIcon } from '@phosphor-icons/react/dist/csr/SkipForward'
import { WaveformIcon } from '@phosphor-icons/react/dist/csr/Waveform'
import { UploadSimpleIcon } from '@phosphor-icons/react/dist/csr/UploadSimple'
import { formatTime } from '../meetings/model'
import { useObjectUrl } from './useObjectUrl'

export interface PlayerHandle {
  seek: (seconds: number) => void
}
interface Props {
  allowFileSelection?: boolean
  file?: File
  src?: string
  onPlaybackError?: () => void
  duration: number
  speaker?: string
  onPosition: (seconds: number) => void
  onFile: (file: File) => void
  metadata?: ReactNode
}

export const AudioPlayer = forwardRef<PlayerHandle, Props>(function AudioPlayer(
  {
    allowFileSelection = true,
    file,
    src,
    onPlaybackError,
    duration: fallbackDuration,
    speaker,
    onPosition,
    onFile,
    metadata,
  },
  ref,
) {
  const phone = usePhone()
  const localUrl = useObjectUrl(file)
  const url = localUrl || src
  const hasSource = Boolean(file || src)
  const audio = useRef<HTMLAudioElement>(null)
  const picker = useRef<HTMLInputElement>(null)
  const initialPosition = hasSource
    ? 0
    : Math.max(0, Math.min(255, fallbackDuration))
  const pendingSeek = useRef<{
    source: string | undefined
    seconds: number
  } | null>(null)
  const playbackRequest = useRef(0)
  const positionRef = useRef(initialPosition)
  const [position, setPosition] = useState(initialPosition)
  const [duration, setDuration] = useState(file ? 0 : fallbackDuration)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [volume, setVolume] = useState(0.8)
  const [muted, setMuted] = useState(false)
  const [error, setError] = useState('')
  const probing = useRef(false)
  const commitPosition = (seconds: number) => {
    positionRef.current = seconds
    setPosition(seconds)
    onPosition(seconds)
  }
  const applyDuration = (seconds: number) => {
    setDuration(seconds)
    const requested =
      pendingSeek.current && pendingSeek.current.source === url
        ? pendingSeek.current.seconds
        : 0
    pendingSeek.current = null
    const next = Math.max(0, Math.min(seconds, requested))
    if (audio.current) audio.current.currentTime = next
    commitPosition(next)
    setError('')
  }
  const seek = (seconds: number) => {
    const value = Math.max(0, Math.min(duration, seconds))
    if (audio.current && hasSource) {
      const waiting = audio.current.readyState < 1 || probing.current
      pendingSeek.current = waiting ? { source: url, seconds } : null
      try {
        // Để phép dò đọc tới cuối WebM; áp mốc tua sau khi biết thời lượng thật.
        if (!probing.current) audio.current.currentTime = value
      } catch (cause) {
        // Một số trình duyệt chưa cho tua trước khi metadata sẵn sàng.
        if (!waiting) throw cause
      }
    }
    commitPosition(value)
  }
  useImperativeHandle(ref, () => ({ seek }))

  useEffect(() => {
    if (!playing || hasSource) return
    let last = performance.now()
    const timer = window.setInterval(() => {
      const now = performance.now()
      const value = Math.min(
        fallbackDuration,
        positionRef.current + ((now - last) / 1000) * speed,
      )
      last = now
      positionRef.current = value
      setPosition(value)
      onPosition(value)
      if (value >= fallbackDuration) setPlaying(false)
    }, 100)
    return () => window.clearInterval(timer)
  }, [playing, hasSource, speed, fallbackDuration, onPosition])
  useEffect(() => {
    const element = audio.current
    return () => {
      playbackRequest.current += 1
      probing.current = false
      element?.pause()
      setPlaying(false)
    }
  }, [url])

  async function toggle() {
    if (playing) {
      playbackRequest.current += 1
      audio.current?.pause()
      setPlaying(false)
      return
    }
    if (position >= duration) seek(0)
    if (hasSource) {
      const request = ++playbackRequest.current
      try {
        await audio.current?.play()
        if (request !== playbackRequest.current) return
        setError('')
      } catch {
        if (request !== playbackRequest.current) return
        setError('Không thể phát file này. Hãy thử định dạng MP3 hoặc WAV.')
        return
      }
    }
    setPlaying(true)
  }
  useEffect(() => {
    const shortcut = (event: KeyboardEvent) => {
      if (
        event.defaultPrevented ||
        event.repeat ||
        event.ctrlKey ||
        event.metaKey ||
        event.altKey
      )
        return
      const target =
        event.target instanceof HTMLElement
          ? event.target
          : document.activeElement
      if (
        target instanceof HTMLElement &&
        target.closest(
          'input,textarea,select,button,a,[contenteditable]:not([contenteditable="false"]),[role="dialog"],[role="alertdialog"]',
        )
      )
        return
      if (!duration) return
      if (event.key === ' ' || event.code === 'Space') {
        event.preventDefault()
        void toggle()
      } else if (event.key === 'ArrowLeft') {
        event.preventDefault()
        seek(positionRef.current - 10)
      } else if (event.key === 'ArrowRight') {
        event.preventDefault()
        seek(positionRef.current + 10)
      }
    }
    window.addEventListener('keydown', shortcut)
    return () => window.removeEventListener('keydown', shortcut)
  })
  const ratio = duration ? Math.max(0, Math.min(1, position / duration)) : 0
  return (
    <section
      className="audio-region"
      aria-label="Player audio cuộc họp"
      aria-keyshortcuts="Space ArrowLeft ArrowRight"
    >
      <div className="audio-player">
        <div className="audio-caption">
          <span>
            <WaveformIcon size={17} />
            Bản ghi cuộc họp
          </span>
          <small>
            {file?.name ||
              (src
                ? 'Bản ghi cuộc họp trên máy chủ'
                : 'Chưa chọn file audio · mô phỏng')}
          </small>
          {allowFileSelection && (
            <>
              <button
                className="button secondary small"
                aria-label="Chọn audio để nghe thử"
                title={file?.name || 'Chọn audio để nghe thử'}
                onClick={() => picker.current?.click()}
              >
                <UploadSimpleIcon />
                <span>Chọn audio</span>
              </button>
              <input
                hidden
                type="file"
                accept="audio/*,.webm,.mp4"
                ref={picker}
                aria-label="Chọn audio cho player"
                onChange={(e) => {
                  const chosen = e.target.files?.[0]
                  if (chosen) onFile(chosen)
                  e.target.value = ''
                }}
              />
            </>
          )}
        </div>
        <div
          className="waveform"
          style={{ '--progress': `${ratio * 100}%` } as React.CSSProperties}
        >
          {phone ? (
            <Wave count={49} progress={ratio} phase={0} />
          ) : (
            <div className="waveform-bars" aria-hidden="true">
              {Array.from({ length: 180 }, (_, i) => (
                <i
                  key={i}
                  className={i / 180 <= ratio ? 'heard' : ''}
                  style={{
                    height: `${10 + Math.abs(Math.sin(i * 1.73) * Math.cos(i * 0.39)) * 36}px`,
                  }}
                />
              ))}
            </div>
          )}
          <input
            aria-label="Tua bản ghi"
            type="range"
            min="0"
            max={duration || 1}
            value={Math.min(position, duration || 0)}
            step=".1"
            disabled={!duration}
            onChange={(e) => seek(Number(e.target.value))}
          />
        </div>
        <div className="time-ruler" aria-hidden="true">
          {[0, 0.2, 0.4, 0.6, 0.8, 1].map((n) => (
            <span key={n}>{formatTime(n * duration)}</span>
          ))}
        </div>
        <div className="audio-controls">
          <div className="transport">
            <button
              className="icon-button skip-button"
              title="Lùi 10 giây"
              aria-label="Lùi 10 giây"
              onClick={() => seek(position - 10)}
              disabled={!duration}
            >
              {phone ? (
                <SymbolIcon name="replay" size={27} />
              ) : (
                <>
                  <SkipBackIcon />
                  <span>10</span>
                </>
              )}
            </button>
            <button
              className="play-button"
              aria-label={
                playing
                  ? 'Tạm dừng'
                  : hasSource
                    ? 'Phát audio'
                    : 'Phát thử giao diện'
              }
              onClick={() => void toggle()}
              disabled={!duration}
            >
              {phone ? (
                <SymbolIcon name={playing ? 'pause' : 'play'} size={29} />
              ) : playing ? (
                <PauseIcon weight="fill" />
              ) : (
                <PlayIcon weight="fill" />
              )}
            </button>
            <button
              className="icon-button skip-button"
              title="Tiến 10 giây"
              aria-label="Tiến 10 giây"
              onClick={() => seek(position + 10)}
              disabled={!duration}
            >
              <SkipForwardIcon />
              <span>10</span>
            </button>
          </div>
          <div className="play-time mono">
            <strong>{formatTime(position)}</strong>
            <span>
              {!phone && '/ '}
              {formatTime(duration)}
            </span>
          </div>
          <span className="current-speaker">
            {(file || speaker) && (
              <>
                <span className="playing-dot" />
                <span>{file ? 'Audio trên máy' : speaker}</span>
              </>
            )}
          </span>
          <div className="playback-options">
            <select
              aria-label="Tốc độ phát"
              value={speed}
              onChange={(e) => {
                const value = Number(e.target.value)
                setSpeed(value)
                if (audio.current) audio.current.playbackRate = value
              }}
            >
              {[0.75, 1, 1.25, 1.5, 2].map((n) => (
                <option key={n} value={n}>
                  {n}×
                </option>
              ))}
            </select>
            <button
              className="icon-button volume-button"
              aria-label={muted ? 'Bật âm thanh' : 'Tắt âm thanh'}
              onClick={() => setMuted((v) => !v)}
            >
              {muted ? <SpeakerSlashIcon /> : <SpeakerHighIcon />}
            </button>
            <input
              className="volume-slider"
              aria-label="Âm lượng"
              type="range"
              min="0"
              max="1"
              step=".01"
              value={volume}
              onChange={(e) => {
                const value = Number(e.target.value)
                setVolume(value)
                if (audio.current) audio.current.volume = value
              }}
            />
          </div>
        </div>
      </div>
      <div className="audio-footer">
        {metadata}
        <p className="audio-note">
          {src && !file
            ? 'Bản ghi từ máy chủ · bấm mốc dẫn chứng để nghe lại.'
            : file
              ? 'File phát tại máy bạn; waveform và transcript bên dưới vẫn là minh họa.'
              : 'Player đang mô phỏng. Chọn audio trên máy để nghe bản ghi thật.'}
        </p>
      </div>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <audio
        ref={audio}
        src={url}
        preload="metadata"
        muted={muted}
        onLoadedMetadata={(e) => {
          const element = e.currentTarget
          element.volume = volume
          element.playbackRate = speed
          if (Number.isFinite(element.duration) && element.duration > 0) {
            probing.current = false
            applyDuration(element.duration)
            return
          }
          // WebM từ MediaRecorder không ghi thời lượng vào header nên `duration` là Infinity.
          // Tua tới rất xa để trình duyệt đọc tới cuối file và báo thời lượng thật qua
          // durationchange; trong lúc chờ dùng thời lượng máy chủ trả về nếu có.
          if (fallbackDuration > 0) {
            setDuration(fallbackDuration)
            setError('')
          }
          probing.current = true
          element.currentTime = Number.MAX_SAFE_INTEGER
        }}
        onDurationChange={(e) => {
          const element = e.currentTarget
          if (
            !probing.current ||
            !Number.isFinite(element.duration) ||
            element.duration <= 0
          )
            return
          probing.current = false
          applyDuration(element.duration)
        }}
        onSeeked={(e) => {
          if (!probing.current) return
          const element = e.currentTarget
          probing.current = false
          if (Number.isFinite(element.duration) && element.duration > 0) {
            applyDuration(element.duration)
            return
          }
          if (fallbackDuration > 0) {
            applyDuration(fallbackDuration)
            return
          }
          // Tua xong vẫn không ra thời lượng và không có fallback thì báo lỗi.
          element.currentTime = 0
          commitPosition(0)
          setError(
            'Không đọc được thời lượng audio. Hãy thử file MP3 hoặc WAV.',
          )
        }}
        onTimeUpdate={(e) => {
          if (hasSource && !probing.current)
            commitPosition(e.currentTarget.currentTime)
        }}
        onPlay={() => setPlaying(true)}
        onPause={() => {
          playbackRequest.current += 1
          setPlaying(false)
        }}
        onEnded={() => {
          playbackRequest.current += 1
          setPlaying(false)
        }}
        onError={() => {
          if (hasSource) {
            playbackRequest.current += 1
            onPlaybackError?.()
            setError('Trình duyệt không đọc được file audio này.')
            setPlaying(false)
          }
        }}
      />
    </section>
  )
})
