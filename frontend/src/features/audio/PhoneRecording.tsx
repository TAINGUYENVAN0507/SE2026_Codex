import { useState } from 'react'
import { SymbolIcon, Wave } from '../../components/PhoneUI'
import { formatTime } from '../meetings/model'
import { Dialog } from '../../components/Dialog'
import type { useRecorder } from './useRecorder'

export function PhoneRecording({
  title,
  record,
  onDiscard,
}: {
  title: string
  record: ReturnType<typeof useRecorder>
  onDiscard: () => void
}) {
  const [discard, setDiscard] = useState(false)
  const pause = record.pauseControl
  const paused = pause?.paused
  const elapsed = record.elapsed
  const levels = record.levels?.slice(-79) ?? []
  const clock = formatTime(elapsed)
  return (
    <main className="phone-recording">
      <p role="status">{paused ? 'Đã tạm dừng' : 'Đang ghi âm'}</p>
      <h1>{title.trim() || 'Cuộc họp mới'}</h1>
      <time>{clock.length === 5 ? '00:' + clock : clock.padStart(8, '0')}</time>
      <div className="meter">
        {levels.length > 0 ? (
          <Wave
            levels={[...Array<number>(79 - levels.length).fill(0), ...levels]}
            count={79}
          />
        ) : (
          <SymbolIcon name="mic" size={56} />
        )}
        <div className="ticks">
          {[8, 6, 4, 2, 0].map((n) => (
            <span key={n}>{elapsed >= n ? formatTime(elapsed - n) : ''}</span>
          ))}
        </div>
      </div>
      {record.error && <p role="alert">{record.error}</p>}
      <div className="record-controls">
        <button onClick={() => setDiscard(true)}>
          <SymbolIcon name="delete" size={24} />
          Hủy
        </button>
        {pause && (
          <button
            disabled={pause.changingPause}
            className="pause"
            onClick={pause.togglePause}
          >
            <SymbolIcon name={paused ? 'play' : 'pause'} size={40} />
            {paused ? 'Tiếp tục' : 'Tạm dừng'}
          </button>
        )}
        <button
          className="finish"
          disabled={pause?.changingPause}
          aria-label="Dừng ghi âm"
          onClick={record.stop}
        >
          <SymbolIcon name="stop" size={31} />
          Kết thúc
        </button>
      </div>
      {discard && (
        <Dialog title="Xóa bản ghi này?" onClose={() => setDiscard(false)}>
          <div className="discard-message">
            <SymbolIcon name="delete" size={56} />
            <p>Bạn sẽ không thể khôi phục bản ghi.</p>
          </div>
          <div className="delete-actions">
            <button
              className="button primary"
              onClick={() => setDiscard(false)}
            >
              Giữ bản ghi
            </button>
            <button className="button danger" onClick={onDiscard}>
              Xóa bản ghi
            </button>
          </div>
        </Dialog>
      )}
    </main>
  )
}
