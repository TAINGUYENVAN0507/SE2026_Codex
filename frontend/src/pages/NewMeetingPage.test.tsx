import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import {
  createMemoryRouter,
  RouterProvider,
  Route,
  Routes,
  useLocation,
} from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DemoStore, useMeetings } from '../features/meetings/DemoStore'
import { installFakeApp } from '../test/fakeApp'
import { NewMeetingPage } from './NewMeetingPage'
import userMe from '../../../contracts/fixtures/api/user_me.json'
import configFixture from '../../../contracts/fixtures/api/config.json'

class FakeXHR {
  static instances: FakeXHR[] = []
  upload = { onprogress: null as ((event: ProgressEvent) => void) | null }
  onload: (() => void) | null = null
  onerror: (() => void) | null = null
  onabort: (() => void) | null = null
  status = 0
  responseText = ''
  headers: Record<string, string> = {}
  body: FormData | null = null
  aborted = false

  constructor() {
    FakeXHR.instances.push(this)
  }

  open() {}
  setRequestHeader(name: string, value: string) {
    this.headers[name] = value
  }
  send(body: FormData) {
    this.body = body
  }
  abort() {
    this.aborted = true
    this.onabort?.()
  }
  finish(status: number, code: string) {
    this.status = status
    this.responseText = JSON.stringify({
      error: {
        code,
        message: 'Backend message',
        details: null,
        request_id: null,
      },
    })
    this.onload?.()
  }
}

function Location() {
  const location = useLocation()
  const { meetings } = useMeetings()
  return (
    <output
      aria-label="Đường dẫn hiện tại"
      data-retained={meetings.some((meeting) => meeting.id === 'created')}
    >
      {location.pathname}
    </output>
  )
}

function renderPage(config: typeof configFixture | null = configFixture) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  client.setQueryData(['me'], userMe)
  if (config) client.setQueryData(['config'], config)
  const router = createMemoryRouter(
    [
      {
        path: '*',
        element: (
          <>
            <Location />
            <Routes>
              <Route path="/meetings/new" element={<NewMeetingPage />} />
              <Route path="/meetings" element={<p>Danh sách</p>} />
              <Route path="/login" element={<p>Đăng nhập</p>} />
              <Route
                path="/meetings/:meetingId"
                element={<p>Trang chi tiết</p>}
              />
            </Routes>
          </>
        ),
      },
    ],
    { initialEntries: ['/meetings', '/meetings/new'] },
  )
  return {
    router,
    ...render(
      <QueryClientProvider client={client}>
        <DemoStore>
          <RouterProvider router={router} />
        </DemoStore>
      </QueryClientProvider>,
    ),
  }
}

async function submitFile() {
  const user = userEvent.setup()
  fireEvent.change(screen.getByLabelText('Chọn file audio'), {
    target: {
      files: [new File(['audio'], 'meeting.wav', { type: 'audio/wav' })],
    },
  })
  await user.click(
    screen.getByRole('checkbox', { name: /Tôi xác nhận đã có sự đồng ý/ }),
  )
  await user.click(screen.getByRole('button', { name: 'Tạo biên bản' }))
  expect(FakeXHR.instances).toHaveLength(1)
}

beforeEach(() => {
  vi.stubGlobal('XMLHttpRequest', FakeXHR)
  // FE-22: thanh trên cùng hỏi số tin chưa đọc mỗi lần mở trang.
  vi.spyOn(globalThis, 'fetch').mockImplementation(async () =>
    Response.json({ items: [] }),
  )
  vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:test')
  vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
})

afterEach(() => {
  FakeXHR.instances = []
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

it('FE-05: talks to users, not to developers', () => {
  renderPage()
  expect(document.body).not.toHaveTextContent(/API|mô phỏng/)
})

describe('SH-06 consent', () => {
  it('says that the recording may be shared with other people', () => {
    renderPage()
    expect(
      screen.getByRole('checkbox', {
        name: /Tôi xác nhận đã có sự đồng ý.*kể cả khi chia sẻ cuộc họp cho người khác/,
      }),
    ).toBeRequired()
  })
})

describe('FE-05 upload page', () => {
  it('stays on the upload page after cancellation and reuses the key on retry', async () => {
    const user = userEvent.setup()
    renderPage()
    await submitFile()
    const firstKey = FakeXHR.instances[0].headers['Idempotency-Key']
    expect(firstKey).toBeTruthy()

    await user.click(screen.getByRole('button', { name: 'Hủy tải lên' }))
    expect(FakeXHR.instances[0].aborted).toBe(true)
    expect(screen.getByRole('button', { name: 'Tạo biên bản' })).toBeEnabled()
    expect(screen.getByLabelText('Đường dẫn hiện tại')).toHaveTextContent(
      '/meetings/new',
    )
    expect(screen.queryByText('Trang chi tiết')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Tạo biên bản' }))
    expect(FakeXHR.instances[1].headers['Idempotency-Key']).toBe(firstKey)
  })

  it.each([
    [
      400,
      'BAD_REQUEST',
      'Yêu cầu không hợp lệ. Hãy kiểm tra thông tin rồi thử lại.',
    ],
    [409, 'CONFLICT', 'Yêu cầu xung đột với dữ liệu hiện tại. Hãy thử lại.'],
    [413, 'FILE_TOO_LARGE', 'File audio vượt quá dung lượng cho phép.'],
    [415, 'UNSUPPORTED_MEDIA_TYPE', 'Định dạng file audio chưa được hỗ trợ.'],
    [422, 'CONSENT_REQUIRED', 'Cần xác nhận sự đồng ý trước khi tiếp tục.'],
  ])(
    'shows the Vietnamese message for HTTP %i',
    async (status, code, message) => {
      renderPage()
      await submitFile()
      await act(async () => FakeXHR.instances[0].finish(status, code))
      expect(await screen.findByRole('alert')).toHaveTextContent(message)
      expect(screen.getByLabelText('Đường dẫn hiện tại')).toHaveTextContent(
        '/meetings/new',
      )
    },
  )
})

describe('FE-05: số người nói dự kiến', () => {
  it('sends nothing by default, so the pipeline counts the speakers', async () => {
    renderPage()
    await submitFile()
    expect(FakeXHR.instances[0].body?.has('num_speakers')).toBe(false)
  })
  it('sends the chosen number and locks it while uploading', async () => {
    const user = userEvent.setup()
    renderPage()
    await user.click(screen.getByText('Tùy chọn cuộc họp'))
    const select = screen.getByRole('combobox', {
      name: 'Số người nói dự kiến',
    })
    expect(select).toHaveDisplayValue('Tự động')
    await user.selectOptions(select, '3 người')
    await submitFile()
    expect(FakeXHR.instances[0].body?.get('num_speakers')).toBe('3')
    expect(select).toBeDisabled()
  })
})

describe('FE-16: bàn phím và tiến độ upload', () => {
  it('opens the native picker with Tab/Enter and announces numeric progress', async () => {
    const user = userEvent.setup()
    renderPage()
    const picker = screen.getByLabelText('Chọn file audio')
    const clicked = vi.spyOn(picker, 'click')
    screen.getByRole('button', { name: 'Tải file audio' }).focus()
    await user.tab()
    expect(screen.getByRole('button', { name: 'Ghi âm' })).toHaveFocus()
    await user.tab()
    expect(
      screen.getByRole('button', { name: 'Chọn file trên máy' }),
    ).toHaveFocus()
    await user.keyboard('{Enter}')
    expect(clicked).toHaveBeenCalledOnce()
    await submitFile()
    act(() =>
      FakeXHR.instances[0].upload.onprogress?.({
        lengthComputable: true,
        loaded: 42,
        total: 100,
      } as ProgressEvent),
    )
    const bar = screen.getByRole('progressbar', { name: 'Tiến độ tải lên' })
    expect(bar).toHaveAttribute('aria-valuenow', '42')
    expect(bar).toHaveAttribute('aria-valuemin', '0')
    expect(bar).toHaveAttribute('aria-valuemax', '100')
    screen.getByRole('button', { name: 'Hủy tải lên' }).focus()
    await user.keyboard('{Enter}')
    expect(FakeXHR.instances[0].aborted).toBe(true)
    expect(
      screen.getByRole('status', { name: 'Trạng thái tải lên' }),
    ).toHaveTextContent('Đã hủy tải lên')
  })
})

describe('FE-16: lỗi hồi quy upload từ bug bash', () => {
  it('uses server formats in the picker and rejects a format the server excludes', async () => {
    renderPage({ ...configFixture, allowed_extensions: ['.wav'] })
    expect(screen.getByLabelText('Chọn file audio')).toHaveAttribute(
      'accept',
      '.wav',
    )
    fireEvent.change(screen.getByLabelText('Chọn file audio'), {
      target: {
        files: [new File(['audio'], 'meeting.mp4', { type: 'video/mp4' })],
      },
    })
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Định dạng chưa hỗ trợ',
    )
    expect(screen.getByRole('button', { name: 'Tạo biên bản' })).toBeDisabled()
    expect(FakeXHR.instances).toHaveLength(0)
  })
  it('rejects an audio file above the server upload limit', async () => {
    renderPage({ ...configFixture, max_upload_mb: 1 })
    fireEvent.change(screen.getByLabelText('Chọn file audio'), {
      target: {
        files: [
          new File([new Uint8Array(2 * 1024 * 1024)], 'large.wav', {
            type: 'audio/wav',
          }),
        ],
      },
    })
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'File vượt quá 1 MB',
    )
    expect(FakeXHR.instances).toHaveLength(0)
  })
  it('locks source and metadata while uploading and unlocks them after cancellation', async () => {
    const user = userEvent.setup()
    renderPage()
    await submitFile()
    for (const name of ['Tải file audio', 'Ghi âm'])
      expect(screen.getByRole('button', { name })).toBeDisabled()
    expect(screen.getByRole('textbox', { name: 'Tên cuộc họp' })).toBeDisabled()
    expect(screen.getByRole('checkbox')).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Ghi âm' }))
    expect(
      screen.queryByRole('region', { name: 'Ghi âm' }),
    ).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Hủy tải lên' }))
    expect(screen.getByRole('button', { name: 'Ghi âm' })).toBeEnabled()
    expect(screen.getByRole('textbox', { name: 'Tên cuộc họp' })).toBeEnabled()
    expect(screen.getByRole('checkbox')).toBeEnabled()
  })
  it('blocks selection while config is unavailable and lets the user retry', async () => {
    const user = userEvent.setup()
    const loadConfig = vi
      .fn<() => Promise<Response>>()
      .mockRejectedValueOnce(new TypeError('offline'))
      .mockResolvedValue(Response.json(configFixture))
    vi.mocked(globalThis.fetch).mockImplementation(async (input) =>
      (input as Request).url.endsWith('/config')
        ? loadConfig()
        : Response.json({ items: [] }),
    )
    renderPage(null)
    expect(
      screen.getByRole('button', { name: 'Chọn file trên máy' }),
    ).toBeDisabled()
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Không tải được giới hạn upload',
    )
    await user.click(
      screen.getByRole('button', { name: 'Thử tải lại cấu hình' }),
    )
    expect(await screen.findByText(/tối đa 200 MB/)).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Chọn file trên máy' }),
    ).toBeEnabled()
    expect(loadConfig).toHaveBeenCalledTimes(2)
  })
})

describe('FE-23: giao diện ghi âm trên điện thoại', () => {
  beforeEach(() => {
    const media = Object.assign(new EventTarget(), { matches: true })
    vi.stubGlobal('matchMedia', () => media)
  })

  it('chỉ nghe thử URL blob của tệp đã chọn và thu hồi khi đổi tệp', async () => {
    const user = userEvent.setup()
    const { container, unmount } = renderPage()
    const picker = screen.getByLabelText('Chọn file audio')
    const openPicker = vi.spyOn(picker, 'click')
    await user.click(screen.getByRole('button', { name: 'Tải tệp lên' }))
    expect(openPicker).toHaveBeenCalledOnce()
    const choose = (name: string) => {
      const file = new File(['test'], name, { type: 'audio/wav' })
      fireEvent.change(picker, { target: { files: [file] } })
      expect(URL.createObjectURL).toHaveBeenLastCalledWith(file)
    }
    const local = 'blob:' + window.location.origin + '/'
    vi.mocked(URL.createObjectURL)
      .mockReturnValueOnce(local + 'first')
      .mockReturnValueOnce('https://example.invalid/remote.wav')
      .mockReturnValueOnce('blob:https://example.invalid/other')
      .mockReturnValueOnce(local + 'last')
    choose('Bản <b>mới</b>.wav')
    expect(screen.getByText('Bản <b>mới</b>.wav')).toBeVisible()
    const preview = () => container.querySelector('audio')
    expect(preview()).toHaveAttribute('src', local + 'first')
    choose('khác.wav')
    expect(URL.revokeObjectURL).toHaveBeenCalledWith(local + 'first')
    expect(preview()).not.toHaveAttribute('src')
    choose('khác nguồn.wav')
    expect(preview()).not.toHaveAttribute('src')
    choose('cuối.wav')
    expect(preview()).toHaveAttribute('src', local + 'last')
    unmount()
    expect(URL.revokeObjectURL).toHaveBeenCalledWith(local + 'last')
    expect(FakeXHR.instances).toHaveLength(0)
  })

  it('dùng thời gian và mức âm của iOS, giữ phiên sau khi đóng xác nhận rồi xóa khi người dùng đồng ý', async () => {
    const user = userEvent.setup()
    const status = (paused: boolean) => ({
      state: 'recording',
      can_pause: true,
      paused,
      elapsed_ms: 3723000,
      levels: [0.25, 0.8],
    })
    const calls = installFakeApp(
      {
        'MeetingApp.recordingStatus': () => status(false),
        'MeetingApp.setRecordingPaused': ({ paused }) =>
          status(Boolean(paused)),
        'MeetingApp.discardRecording': () => undefined,
      },
      'ios',
    )
    const { container } = renderPage()
    const press = async (name: string) =>
      user.click(await screen.findByRole('button', { name }))
    expect(await screen.findByText('01:02:03')).toBeVisible()
    const bars = container.querySelectorAll('.meter .sound-wave i')
    expect(bars).toHaveLength(79)
    expect(bars[78]).toHaveStyle({ height: '80%' })
    await press('Tạm dừng')
    expect(screen.getByText('Đã tạm dừng')).toBeVisible()
    await press('Hủy')
    await press('Giữ bản ghi')
    expect(screen.getByText('Đã tạm dừng')).toBeVisible()
    expect(calls.map(([method]) => method)).not.toContain(
      'MeetingApp.discardRecording',
    )
    await press('Tiếp tục')
    expect(screen.getByText('Đang ghi âm')).toBeVisible()
    await press('Hủy')
    await press('Xóa bản ghi')
    expect(await screen.findByText('Danh sách')).toBeVisible()
    expect(
      calls.filter(([method]) => method === 'MeetingApp.discardRecording'),
    ).toHaveLength(1)
    expect(FakeXHR.instances).toHaveLength(0)
  })

  it('giữ tên đã nhập và cho nghe lại trước khi gửi trên bản iOS chưa có mức âm', async () => {
    const user = userEvent.setup()
    installFakeApp(
      {
        'MeetingApp.recordingStatus': () => ({ state: 'idle', elapsed_ms: 0 }),
        'MeetingApp.startRecording': () => undefined,
        'MeetingApp.stopRecording': () => ({
          size: 4,
          duration_ms: 12000,
          mime_type: 'audio/mp4',
        }),
        'MeetingApp.readRecording': () => ({ data: btoa('fake') }),
        'MeetingApp.discardRecording': () => undefined,
      },
      'ios',
    )
    renderPage()
    const start = screen.getByRole('button', { name: 'Bắt đầu ghi âm' })
    expect(start).toBeDisabled()
    await user.type(
      screen.getByRole('textbox', { name: 'Tên cuộc họp' }),
      'Kế hoạch',
    )
    await user.click(screen.getByRole('checkbox'))
    await user.click(start)
    expect(
      await screen.findByRole('heading', { name: 'Kế hoạch' }),
    ).toBeVisible()
    expect(screen.getByText('00:00:00')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Tạm dừng' })).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Dừng ghi âm' }))
    expect(await screen.findByText(/Nghe thử trên máy/)).toBeVisible()
    expect(screen.getByRole('textbox', { name: 'Tên cuộc họp' })).toHaveValue(
      'Kế hoạch',
    )
    expect(screen.getByRole('button', { name: 'Ghi lại' })).toBeEnabled()
    expect(FakeXHR.instances).toHaveLength(0)
  })
})

describe('trong app điện thoại', () => {
  afterEach(() => vi.unstubAllGlobals())

  async function startRecording() {
    const user = userEvent.setup()
    let state = 'idle'
    const calls = installFakeApp({
      'MeetingApp.recordingStatus': () => ({ state, elapsed_ms: 0 }),
      'MeetingApp.startRecording': () => {
        state = 'recording'
      },
      'MeetingApp.stopRecording': () => ({
        size: 4,
        duration_ms: 12_000,
        mime_type: 'audio/mp4',
      }),
      'MeetingApp.readRecording': () => ({ data: btoa('fake') }),
      'MeetingApp.discardRecording': () => undefined,
    })
    const { router } = renderPage({ ...configFixture, max_duration_sec: 900 })
    await user.click(screen.getByRole('button', { name: 'Ghi âm' }))
    await user.click(screen.getByRole('checkbox'))
    await user.click(screen.getByRole('button', { name: 'Bắt đầu ghi âm' }))
    return { user, calls, router }
  }

  it('dùng thời lượng máy chủ cho giao diện và bộ ghi trong app', async () => {
    const { calls } = await startRecording()
    expect(screen.getByText('Đang ghi âm · tối đa 15 phút')).toBeVisible()
    expect(
      screen.queryByRole('button', { name: 'Tạm dừng' }),
    ).not.toBeInTheDocument()
    expect(calls).toContainEqual([
      'MeetingApp.startRecording',
      {
        max_duration_sec: 900,
        max_upload_mb: configFixture.max_upload_mb,
        owner_id: userMe.user.id,
      },
    ])
  })

  it('Android hỗ trợ tạm dừng và tiếp tục ngay trong phiên đang ghi', async () => {
    const user = userEvent.setup()
    let paused = false
    const status = () => ({
      state: 'recording',
      can_pause: true,
      paused,
      elapsed_ms: 12_000,
    })
    const calls = installFakeApp({
      'MeetingApp.recordingStatus': status,
      'MeetingApp.setRecordingPaused': (args) => {
        paused = Boolean(args.paused)
        return status()
      },
      'MeetingApp.discardRecording': () => undefined,
    })
    renderPage()
    await user.click(await screen.findByRole('button', { name: 'Tạm dừng' }))
    expect(screen.getByText('Đã tạm dừng ghi âm')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Dừng ghi âm' })).toBeEnabled()
    await user.click(screen.getByRole('button', { name: 'Tiếp tục ghi' }))
    expect(
      await screen.findByRole('button', { name: 'Tạm dừng' }),
    ).toBeEnabled()
    expect(
      calls.filter(([method]) => method === 'MeetingApp.setRecordingPaused'),
    ).toEqual([
      [
        'MeetingApp.setRecordingPaused',
        { paused: true, owner_id: userMe.user.id },
      ],
      [
        'MeetingApp.setRecordingPaused',
        { paused: false, owner_id: userMe.user.id },
      ],
    ])
  })

  it('quay lại khi đang ghi thì hỏi trước, chỉ xóa sau khi xác nhận', async () => {
    const { user, calls, router } = await startRecording()
    await act(() => router.navigate(-1))
    await user.click(await screen.findByRole('button', { name: 'Ở lại' }))
    expect(screen.getByRole('button', { name: 'Dừng ghi âm' })).toBeVisible()
    expect(calls.map(([method]) => method)).not.toContain(
      'MeetingApp.discardRecording',
    )
    await user.click(screen.getByRole('link', { name: 'Hủy' }))
    await user.click(await screen.findByRole('button', { name: 'Bỏ bản ghi' }))
    expect(await screen.findByText('Danh sách')).toBeVisible()
    expect(calls.map(([method]) => method)).toContain(
      'MeetingApp.discardRecording',
    )
  })

  it('giữ bản ghi chưa gửi khi ở lại và không lưu file vào bộ nhớ chung sau khi tải lên', async () => {
    const { user } = await startRecording()
    await user.click(screen.getByRole('button', { name: 'Dừng ghi âm' }))
    await screen.findByText(/\.m4a$/)
    const event = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(event)
    expect(event.defaultPrevented).toBe(true)
    await user.click(screen.getByRole('link', { name: 'Nhóm' }))
    await user.click(await screen.findByRole('button', { name: 'Ở lại' }))
    expect(FakeXHR.instances).toHaveLength(0)
    await user.click(screen.getByRole('button', { name: 'Tạo biên bản' }))
    await act(async () => FakeXHR.instances[0].finish(400, 'BAD_REQUEST'))
    await user.click(screen.getByRole('link', { name: 'Hủy' }))
    await user.click(await screen.findByRole('button', { name: 'Ở lại' }))
    expect(URL.revokeObjectURL).not.toHaveBeenCalled()
    await user.click(screen.getByRole('button', { name: 'Tạo biên bản' }))
    const request = FakeXHR.instances[1]
    request.status = 201
    request.responseText = JSON.stringify({ meeting: { id: 'created' } })
    await act(async () => request.onload?.())
    expect(await screen.findByText('Trang chi tiết')).toBeVisible()
    expect(screen.getByLabelText('Đường dẫn hiện tại')).toHaveAttribute(
      'data-retained',
      'false',
    )
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:test')
  })

  it('chỉ đăng xuất sau khi xác nhận bỏ bản ghi', async () => {
    const { user, calls } = await startRecording()
    const logout = vi.fn()
    vi.mocked(globalThis.fetch).mockImplementation(async (input) => {
      if ((input as Request).url.endsWith('/auth/logout')) logout()
      return Response.json({ items: [] })
    })
    await user.click(screen.getByRole('button', { name: 'Đăng xuất' }))
    await user.click(await screen.findByRole('button', { name: 'Ở lại' }))
    expect(logout).not.toHaveBeenCalled()
    await user.click(screen.getByRole('button', { name: 'Đăng xuất' }))
    await user.click(await screen.findByRole('button', { name: 'Bỏ bản ghi' }))
    expect(await screen.findByText('Đăng nhập')).toBeVisible()
    expect(logout).toHaveBeenCalledOnce()
    expect(calls.map(([method]) => method)).toContain(
      'MeetingApp.discardRecording',
    )
  })

  it('đợi cập nhật giới hạn trước khi đọc bản ghi quá lớn và không gửi tự động', async () => {
    const user = userEvent.setup()
    const size = 1024 * 1024 + 1
    const read = vi.fn(({ length }) => ({ data: btoa('a'.repeat(length)) }))
    const discard = vi.fn()
    installFakeApp({
      'MeetingApp.recordingStatus': () => ({
        state: 'finished',
        recoverable: true,
        elapsed_ms: 1000,
      }),
      'MeetingApp.stopRecording': () => ({
        size,
        duration_ms: 1000,
        mime_type: 'audio/mp4',
      }),
      'MeetingApp.readRecording': read,
      'MeetingApp.discardRecording': discard,
    })
    vi.mocked(globalThis.fetch).mockImplementation(async (input) =>
      Response.json(
        (input as Request).url.endsWith('/config')
          ? { ...configFixture, max_upload_mb: 2 }
          : { items: [] },
      ),
    )
    renderPage({ ...configFixture, max_upload_mb: 1 })
    const refresh = await screen.findByRole('button', {
      name: 'Cập nhật giới hạn',
    })
    expect(read).not.toHaveBeenCalled()
    expect(discard).not.toHaveBeenCalled()
    await user.click(refresh)
    await user.click(
      await screen.findByRole('button', { name: 'Thử lấy lại bản ghi' }),
    )
    expect(await screen.findByText(/\.m4a$/)).toBeVisible()
    expect(discard).toHaveBeenCalledOnce()
    expect(FakeXHR.instances).toHaveLength(0)
  })

  it('đọc lại bản ghi ngay trên trang khi lần đọc đầu bị lỗi', async () => {
    const user = userEvent.setup()
    const read = vi
      .fn()
      .mockRejectedValueOnce(new Error('lỗi đọc'))
      .mockResolvedValue({ data: btoa('fake') })
    const discard = vi.fn()
    installFakeApp({
      'MeetingApp.recordingStatus': () => ({
        state: 'recording',
        elapsed_ms: 12_000,
      }),
      'MeetingApp.stopRecording': () => ({
        size: 4,
        duration_ms: 12_000,
        mime_type: 'audio/mp4',
      }),
      'MeetingApp.readRecording': read,
      'MeetingApp.discardRecording': discard,
    })
    renderPage()
    await user.click(await screen.findByRole('button', { name: 'Dừng ghi âm' }))
    await user.click(
      await screen.findByRole('button', { name: 'Thử lấy lại bản ghi' }),
    )
    expect(await screen.findByText(/\.m4a$/)).toBeVisible()
    expect(read).toHaveBeenCalledTimes(2)
    expect(discard).toHaveBeenCalledTimes(1)
    expect(screen.queryByText(/Chưa lấy được bản ghi/)).not.toBeInTheDocument()
  })

  it('hủy sau lỗi đọc sẽ xóa bản tạm và mở lại phần chọn nguồn', async () => {
    const user = userEvent.setup()
    const discard = vi.fn()
    installFakeApp({
      'MeetingApp.recordingStatus': () => ({
        state: 'recording',
        elapsed_ms: 12_000,
      }),
      'MeetingApp.stopRecording': () => ({
        size: 4,
        duration_ms: 12_000,
        mime_type: 'audio/mp4',
      }),
      'MeetingApp.readRecording': () => ({ data: '' }),
      'MeetingApp.discardRecording': discard,
    })
    renderPage()
    await user.click(await screen.findByRole('button', { name: 'Dừng ghi âm' }))
    const cancel = await screen.findByRole('button', { name: 'Hủy bản ghi' })
    const upload = screen.getByRole('button', { name: 'Tải file audio' })
    expect(upload).toBeDisabled()
    await user.click(cancel)
    expect(discard).toHaveBeenCalledTimes(1)
    expect(upload).toBeEnabled()
    expect(screen.queryByText(/Chưa lấy được bản ghi/)).not.toBeInTheDocument()
  })

  it('mở lại trang khi app đang ghi thì hiện ngay phần ghi âm', async () => {
    installFakeApp({
      'MeetingApp.recordingStatus': () => ({
        state: 'recording',
        elapsed_ms: 65_000,
      }),
      'MeetingApp.discardRecording': () => undefined,
    })
    renderPage()
    expect(
      await screen.findByRole('button', { name: 'Dừng ghi âm' }),
    ).toBeVisible()
    expect(screen.queryByText('Kéo file audio vào đây')).not.toBeInTheDocument()
  })

  it('ghi âm xong giữ đúng tên mặc định theo ngày giờ và đổi trạng thái phù hợp với nút Ghi lại', async () => {
    const user = userEvent.setup()
    let recordingState = 'idle'
    installFakeApp({
      'MeetingApp.recordingStatus': () => ({
        state: recordingState,
        elapsed_ms: 12_000,
      }),
      'MeetingApp.startRecording': () => {
        recordingState = 'recording'
      },
      'MeetingApp.stopRecording': () => {
        recordingState = 'finished'
        return { size: 4, duration_ms: 12_000, mime_type: 'audio/mp4' }
      },
      'MeetingApp.readRecording': () => ({ data: btoa('fake') }),
      'MeetingApp.discardRecording': () => {
        recordingState = 'idle'
      },
    })
    renderPage()
    await user.click(screen.getByRole('button', { name: 'Ghi âm' }))
    await user.click(
      screen.getByRole('checkbox', { name: /Tôi xác nhận đã có sự đồng ý/ }),
    )
    await user.click(screen.getByRole('button', { name: 'Bắt đầu ghi âm' }))
    await user.click(await screen.findByRole('button', { name: 'Dừng ghi âm' }))
    expect(await screen.findByRole('button', { name: 'Ghi lại' })).toBeVisible()
    expect(
      screen.queryByText('Xác nhận sự đồng ý rồi bấm bắt đầu.'),
    ).not.toBeInTheDocument()
    expect(screen.getByText(/Đã ghi xong/)).toBeVisible()
    expect(
      (
        screen.getByRole('textbox', {
          name: 'Tên cuộc họp',
        }) as HTMLInputElement
      ).value,
    ).toMatch(/^Bản ghi \d{2}-\d{2}-\d{4} \d{2}\.\d{2}$/)
  })
})
