import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { DownloadSimpleIcon } from '@phosphor-icons/react/dist/csr/DownloadSimple'
import { CaretDownIcon } from '@phosphor-icons/react/dist/csr/CaretDown'
import {
  getConfig,
  getMeetingExport,
  type ExportFormat,
  type ExportVariant,
} from '../../api/client'
import { ApiError, isServiceBusy, serviceBusyMessage } from '../../api/errors'
import { exportFilename, saveExport } from './download'

export function ExportMenu({
  meetingId,
  ready,
  readOnly = false,
}: {
  meetingId: string
  ready: boolean
  readOnly?: boolean
}) {
  const configuration = useQuery({
    queryKey: ['config'],
    queryFn: getConfig,
    staleTime: 60_000,
    retry: false,
    enabled: ready,
  })
  const formats = (['txt', 'json', 'md', 'pdf'] as const).filter((format) =>
    configuration.data?.export_formats.includes(format),
  )
  const configMessage = configuration.isError
    ? 'Không tải được cấu hình xuất file.'
    : configuration.isPending
      ? 'Đang tải định dạng xuất…'
      : formats.length === 0
        ? 'Chưa có định dạng xuất được hỗ trợ.'
        : ''
  const [open, setOpen] = useState(false)
  const [variant, setVariant] = useState<ExportVariant>('current')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const root = useRef<HTMLDivElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const restoreFocus = useRef(false)
  useEffect(() => {
    // Chờ React bật lại trigger sau download, rồi mới trả focus cho bàn phím.
    if (!busy && restoreFocus.current) {
      restoreFocus.current = false
      trigger.current?.focus()
    }
  }, [busy, open])
  useEffect(() => {
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false)
    }
    const escape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setOpen(false)
        restoreFocus.current = true
      }
    }
    document.addEventListener('pointerdown', outside)
    if (open) document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [open])

  async function download(format: ExportFormat) {
    if (!ready || busy || configuration.isError || !formats.includes(format))
      return
    setBusy(true)
    setError('')
    try {
      const result = await getMeetingExport(
        meetingId,
        format,
        readOnly ? 'current' : variant,
      )
      await saveExport(result.blob, exportFilename(result.disposition, format))
      setOpen(false)
      restoreFocus.current = true
    } catch (cause) {
      restoreFocus.current = true
      setError(
        isServiceBusy(cause)
          ? serviceBusyMessage(cause)
          : cause instanceof ApiError &&
              (cause.status === 409 || cause.code === 'TRANSCRIPT_NOT_READY')
            ? 'Transcript chưa sẵn sàng. Hãy chờ xử lý xong rồi thử xuất lại.'
            : 'Không thể xuất biên bản. Hãy thử lại.',
      )
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="dropdown" ref={root}>
      <span title={!ready ? 'Transcript chưa sẵn sàng để xuất.' : undefined}>
        <button
          ref={trigger}
          className="button primary"
          aria-expanded={open}
          aria-controls="export-menu"
          disabled={
            !ready || busy || configuration.isError || formats.length === 0
          }
          title={
            !ready
              ? 'Transcript chưa sẵn sàng để xuất.'
              : configMessage || 'Xuất dữ liệu đã lưu trên máy chủ'
          }
          onClick={() => setOpen((value) => !value)}
        >
          <DownloadSimpleIcon />
          {busy ? 'Đang tải file…' : 'Xuất biên bản'}
          <CaretDownIcon size={12} />
        </button>
      </span>
      {ready && configMessage && (
        <p role={configuration.isError ? 'alert' : 'status'}>
          {configMessage}
          {configuration.isError && (
            <button
              type="button"
              disabled={configuration.isFetching}
              onClick={() => void configuration.refetch()}
            >
              Tải lại cấu hình xuất
            </button>
          )}
        </p>
      )}
      {open && !configMessage && (
        <div
          className="export-menu"
          id="export-menu"
          aria-label="Tùy chọn xuất biên bản"
        >
          <label>
            Phiên bản
            <select
              aria-label="Phiên bản xuất"
              value={variant}
              disabled={busy}
              onChange={(event) =>
                setVariant(event.target.value as ExportVariant)
              }
            >
              <option value="current">Bản hiện tại</option>
              {!readOnly && <option value="ai_original">Bản AI gốc</option>}
            </select>
          </label>
          {formats.map((format) => (
            <button
              key={format}
              disabled={busy}
              onClick={() => void download(format)}
            >
              {
                {
                  txt: 'Văn bản (.txt)',
                  json: 'Dữ liệu (.json)',
                  md: 'Markdown (.md)',
                  pdf: 'Bản in (.pdf)',
                }[format]
              }
            </button>
          ))}
        </div>
      )}
      {error && (
        <div className="network-toast" role="alert">
          <span>{error}</span>
          <button className="button quiet small" onClick={() => setError('')}>
            Đóng
          </button>
        </div>
      )}
    </div>
  )
}
