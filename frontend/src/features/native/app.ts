/** Cầu nối tới app điện thoại (thư mục `mobile/`). App nạp chính trang web này trong WebView và
 * gắn sẵn `window.Capacitor`; trên trình duyệt thường thì biến đó không có. */
interface NativeBridge {
  isNativePlatform?: () => boolean
  getPlatform?: () => string
  nativePromise?: (
    plugin: string,
    method: string,
    options?: object,
  ) => Promise<unknown>
}

export interface AppInfo {
  platform: 'android' | 'ios'
  version: string
  server_url: string | null
}
export interface RecordingStatus {
  state: 'idle' | 'recording' | 'finished' | 'failed'
  elapsed_ms: number
  levels?: number[]
  recoverable?: boolean
  can_pause?: boolean
  paused?: boolean
}
export interface FinishedRecording {
  size: number
  duration_ms: number
  mime_type: string
  interrupted?: boolean
  size_limit_reached?: boolean
}

function bridge() {
  return (globalThis as { Capacitor?: NativeBridge }).Capacitor
}

export function isNativeApp(): boolean {
  return bridge()?.isNativePlatform?.() === true
}

export function isAndroidApp(): boolean {
  return isNativeApp() && bridge()?.getPlatform?.() === 'android'
}

async function call<T>(plugin: string, method: string, options: object = {}) {
  const native = bridge()
  if (!native?.nativePromise) throw new Error('Không chạy trong app')
  return (await native.nativePromise(plugin, method, options)) as T
}

export const meetingApp = {
  info: () => call<AppInfo>('MeetingApp', 'info'),
  clearServer: () => call<void>('MeetingApp', 'clearServer'),
  startRecording: (
    maxDurationSec: number,
    maxUploadMb: number,
    ownerId?: string,
  ) =>
    call<RecordingStatus | undefined>('MeetingApp', 'startRecording', {
      max_duration_sec: Math.floor(maxDurationSec),
      max_upload_mb: Math.floor(maxUploadMb),
      owner_id: ownerId,
    }),
  setRecordingPaused: (paused: boolean, ownerId?: string) =>
    call<RecordingStatus>('MeetingApp', 'setRecordingPaused', {
      paused,
      owner_id: ownerId,
    }),
  recordingStatus: (ownerId?: string) =>
    call<RecordingStatus>('MeetingApp', 'recordingStatus', {
      owner_id: ownerId,
    }),
  stopRecording: (ownerId?: string) =>
    call<FinishedRecording>('MeetingApp', 'stopRecording', {
      owner_id: ownerId,
    }),
  readRecording: (offset: number, length: number, ownerId?: string) =>
    call<{ data: string }>('MeetingApp', 'readRecording', {
      offset,
      length,
      owner_id: ownerId,
    }),
  discardRecording: (ownerId?: string) =>
    call<void>('MeetingApp', 'discardRecording', { owner_id: ownerId }),
}

const EXPORT_FOLDER = 'xuat'

function toBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('Không đọc được file xuất'))
    reader.onload = () => resolve(String(reader.result).split(',')[1] ?? '')
    reader.readAsDataURL(blob)
  })
}

/** WebView không tải file từ liên kết `blob:`: ghi file tạm rồi mở bảng chia sẻ của điện thoại,
 * nơi người dùng chọn lưu vào máy hoặc gửi đi. */
export async function saveInApp(blob: Blob, filename: string): Promise<void> {
  const folder = { path: EXPORT_FOLDER, directory: 'CACHE' }
  // Ứng dụng nhận có thể đọc file sau khi bảng chia sẻ đóng, nên chỉ xóa ở lần xuất kế tiếp.
  await call('Filesystem', 'rmdir', { ...folder, recursive: true }).catch(
    () => undefined,
  )
  const { uri } = await call<{ uri: string }>('Filesystem', 'writeFile', {
    path: `${EXPORT_FOLDER}/${filename}`,
    directory: 'CACHE',
    data: await toBase64(blob),
    recursive: true,
  })
  try {
    await call('Share', 'share', { title: filename, files: [uri] })
  } catch (cause) {
    // Capacitor cũng từ chối Promise khi người dùng chủ động đóng bảng chia sẻ.
    if ((cause as { message?: string } | null)?.message !== 'Share canceled')
      throw cause
  }
}
