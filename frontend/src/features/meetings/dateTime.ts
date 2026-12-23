// API lưu UTC; giao diện hiển thị giờ Việt Nam theo structure/contracts.md.
export const MEETING_TIME_ZONE = 'Asia/Ho_Chi_Minh'
export function meetingDay(value: string | Date): string {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: MEETING_TIME_ZONE,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(new Date(value))
  const part = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((item) => item.type === type)!.value
  return `${part('year')}-${part('month')}-${part('day')}`
}
export function meetingClock(value: string | Date): string {
  return new Intl.DateTimeFormat('vi-VN', {
    timeZone: MEETING_TIME_ZONE,
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(value))
}
