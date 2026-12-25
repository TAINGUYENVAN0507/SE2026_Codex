import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DemoStore } from '../features/meetings/DemoStore'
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
  return <output aria-label="Đường dẫn hiện tại">{location.pathname}</output>
}

function renderPage(config: typeof configFixture | null = configFixture) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  client.setQueryData(['me'], userMe)
  if (config) client.setQueryData(['config'], config)
  return render(
    <QueryClientProvider client={client}>
      <DemoStore>
        <MemoryRouter initialEntries={['/meetings/new']}>
          <Location />
          <Routes>
            <Route path="/meetings/new" element={<NewMeetingPage />} />
            <Route
              path="/meetings/:meetingId"
              element={<p>Trang chi tiết</p>}
            />
          </Routes>
        </MemoryRouter>
      </DemoStore>
    </QueryClientProvider>,
  )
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

describe('trong app điện thoại', () => {
  afterEach(() => vi.unstubAllGlobals())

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
