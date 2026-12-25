import { MEETING_TIME_ZONE } from '../meetings/dateTime'

/** Tên mặc định cho bản ghi âm, không chứa ':' hay '/' để hợp lệ trên mọi máy. */
export function recordingFileName(
  extension: string,
  now: Date = new Date(),
): string {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: MEETING_TIME_ZONE,
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(now)
  const part = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((item) => item.type === type)!.value
  return `Bản ghi ${part('day')}-${part('month')}-${part('year')} ${part('hour')}.${part('minute')}.${extension}`
}
