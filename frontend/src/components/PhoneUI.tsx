import { Link } from 'react-router-dom'
import type { ReactNode } from 'react'

// Bảng mã Material Symbols Rounded, chỉ đóng gói các ký tự dùng trong ứng dụng.
const symbols = {
  wave: 0xe1b8,
  groups: 0xf233,
  chat: 0xe0ca,
  add: 0xe145,
  search: 0xe8b6,
  next: 0xe409,
  cancel: 0xe5c9,
  back: 0xe2ea,
  language: 0xe894,
  mic: 0xe029,
  upload: 0xe9fc,
  audio: 0xeb82,
  check: 0xe86c,
  delete: 0xe872,
  pause: 0xe034,
  stop: 0xe047,
  play: 0xe037,
  pending: 0xef64,
  unchecked: 0xe836,
  forum: 0xe0bf,
  spark: 0xe65f,
  forward: 0xe5c8,
  replay: 0xe059,
  layers: 0xe53b,
  draw: 0xe746,
  campaign: 0xef49,
  send: 0xe5d8,
  moon: 0xe51c,
  bell: 0xe7f4,
  more: 0xe5d3,
  tune: 0xe429,
  close: 0xe14c,
}
export function SymbolIcon({
  name,
  size = 22,
}: {
  name: keyof typeof symbols
  size?: number
}) {
  return (
    <span className="symbol-icon" aria-hidden="true" style={{ fontSize: size }}>
      {String.fromCodePoint(symbols[name])}
    </span>
  )
}
export function PhoneHeader({
  title,
  to = '/meetings',
  action,
  back = 'Cuộc họp',
}: {
  title: string
  to?: string
  action?: ReactNode
  back?: string
}) {
  return (
    <div className="phone-header">
      <Link className="round-action" to={to} aria-label={back}>
        <SymbolIcon name="back" size={19} />
      </Link>
      <strong>{title}</strong>
      {action}
    </div>
  )
}

export function Wave({
  count = 16,
  phase = 1,
  progress = 1,
  levels,
}: {
  count?: number
  phase?: number
  progress?: number
  levels?: number[]
}) {
  return (
    <span aria-hidden="true" className="sound-wave">
      {Array.from({ length: count }, (_, j) => {
        const height = levels
          ? (levels[j] ?? 0)
          : (0.15 + 0.85 * Math.abs(Math.sin(0.19 * j + phase))) *
            (0.22 + 0.78 * Math.abs(Math.cos(1.8 * j * j + phase)))
        return (
          <i
            key={j}
            className={j / count < progress ? 'heard' : ''}
            style={{ height: height * 100 + '%', width: 63 / count + '%' }}
          />
        )
      })}
    </span>
  )
}
