/** Cầu nối tới app điện thoại (thư mục `mobile/`). App nạp chính trang web này trong WebView và
 * gắn sẵn `window.Capacitor`; trên trình duyệt thường thì biến đó không có. */
interface NativeBridge {
  isNativePlatform?: () => boolean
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
}
export interface FinishedRecording {
  size: number
  duration_ms: number
  mime_type: string
  interrupted?: boolean
}

function bridge() {
  return (globalThis as { Capacitor?: NativeBridge }).Capacitor
}

export function isNativeApp(): boolean {
  return bridge()?.isNativePlatform?.() === true
}

async function call<T>(plugin: string, method: string, options: object = {}) {
  const native = bridge()
  if (!native?.nativePromise) throw new Error('Không chạy trong app')
  return (await native.nativePromise(plugin, method, options)) as T
}

export const meetingApp = {
  info: () => call<AppInfo>('MeetingApp', 'info'),
  clearServer: () => call<void>('MeetingApp', 'clearServer'),
  startRecording: (maxDurationSec: number) =>
    call<void>('MeetingApp', 'startRecording', {
      max_duration_sec: Math.floor(maxDurationSec),
    }),
  recordingStatus: () => call<RecordingStatus>('MeetingApp', 'recordingStatus'),
  stopRecording: () => call<FinishedRecording>('MeetingApp', 'stopRecording'),
  readRecording: (offset: number, length: number) =>
    call<{ data: string }>('MeetingApp', 'readRecording', { offset, length }),
  discardRecording: () => call<void>('MeetingApp', 'discardRecording'),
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
