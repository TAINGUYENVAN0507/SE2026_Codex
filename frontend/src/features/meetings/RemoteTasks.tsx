import { ReadOnlyTasks } from './ReadOnlyNotes'
import { useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  createActionItem,
  deleteActionItem,
  listActionItems,
  patchActionItem,
  type ActionItemData,
} from '../../api/client'
import { ApiError, isServiceBusy, serviceBusyMessage } from '../../api/errors'
import { formatDate, type Meeting } from './model'
import { Dialog } from '../../components/Dialog'
import {
  TASK_DESCRIPTION_MAX_LENGTH,
  TASK_ASSIGNEE_NAME_MAX_LENGTH,
} from './limits'
import { EvidenceLinks } from './EvidenceLinks'
import { useUnsavedDraft } from './useUnsavedDraft'

type TaskSnapshot = Pick<
  ActionItemData,
  | 'id'
  | 'version'
  | 'description'
  | 'assignee_name'
  | 'assignee_speaker_id'
  | 'due_date'
>

function conflictSnapshot(cause: ApiError): TaskSnapshot | null {
  const details = cause.details
  const value = details && !Array.isArray(details) ? details.current : null
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null
  const item = value as Record<string, unknown>
  if (
    typeof item.id !== 'string' ||
    typeof item.version !== 'number' ||
    !Number.isInteger(item.version) ||
    item.version < 1 ||
    typeof item.description !== 'string' ||
    !(item.assignee_name === null || typeof item.assignee_name === 'string') ||
    !(
      item.assignee_speaker_id === null ||
      typeof item.assignee_speaker_id === 'string'
    ) ||
    !(item.due_date === null || typeof item.due_date === 'string')
  )
    return null
  return {
    id: item.id,
    version: item.version,
    description: item.description,
    assignee_name: item.assignee_name,
    assignee_speaker_id: item.assignee_speaker_id,
    due_date: item.due_date,
  }
}

interface Draft {
  description: string
  assigneeName: string
  speakerId: string
  dueDate: string
}

function draftFrom(item?: ActionItemData): Draft {
  return {
    description: item?.description ?? '',
    assigneeName: item?.assignee_name ?? '',
    speakerId: item?.assignee_speaker_id ?? '',
    dueDate: item?.due_date ?? '',
  }
}

function EditableRemoteTasks({
  meeting,
  onSeek,
}: {
  meeting: Meeting
  onSeek: (seconds: number) => void
}) {
  const queryClient = useQueryClient()
  const queryKey = ['action-items', meeting.id]
  const query = useQuery({
    queryKey,
    queryFn: () => listActionItems(meeting.id),
  })
  const [editing, setEditing] = useState<string | null>(null)
  const [editingItem, setEditingItem] = useState<ActionItemData | null>(null)
  const [resumeItem, setResumeItem] = useState<TaskSnapshot | null>(null)
  const [recoverable, setRecoverable] = useState(false)
  const [reloading, setReloading] = useState(false)
  const [reloadError, setReloadError] = useState('')
  const [draft, setDraft] = useState<Draft>(() => draftFrom())
  const [error, setError] = useState('')
  const [conflict, setConflict] = useState(false)
  const [busy, setBusy] = useState(false)
  const returnFocus = useRef<HTMLElement | null>(null)

  useUnsavedDraft(
    JSON.stringify(draft) !==
      JSON.stringify(
        draftFrom(editing ? (editingItem ?? undefined) : undefined),
      ),
  )

  function closeDraft() {
    setEditing(null)
    setEditingItem(null)
    setResumeItem(null)
    setDraft(draftFrom())
  }

  function validate(): boolean {
    const length = draft.description.trim().length
    if (length < 1 || length > TASK_DESCRIPTION_MAX_LENGTH) {
      setError(
        `Mô tả công việc cần có từ 1 đến ${TASK_DESCRIPTION_MAX_LENGTH} ký tự.`,
      )
      return false
    }
    return true
  }

  function showError(cause: unknown) {
    if (cause instanceof ApiError && cause.code === 'VERSION_CONFLICT') {
      const current = conflictSnapshot(cause)
      setResumeItem(current?.id === editing ? current : null)
      setRecoverable(true)
      setConflict(true)
    } else if (cause instanceof ApiError && cause.status === 404) {
      setRecoverable(true)
      setError(
        'Công việc không còn trong danh sách hiện tại, có thể đã được thay khi xử lý lại. Bản nháp vẫn được giữ.',
      )
    } else
      setError(
        isServiceBusy(cause)
          ? serviceBusyMessage(cause)
          : cause instanceof ApiError
            ? cause.message
            : 'Không thể lưu công việc. Hãy thử lại.',
      )
  }

  async function reloadTasks() {
    setReloading(true)
    setReloadError('')
    try {
      const current = await listActionItems(meeting.id)
      queryClient.setQueryData(queryKey, current)
      setResumeItem(current.items?.find((item) => item.id === editing) ?? null)
      setConflict(false)
      setError('')
      setRecoverable(false)
      // Không đổi version của bản nháp hoặc áp lên id mới sau khi đọc lại.
    } catch {
      setReloadError(
        'Không tải lại được công việc. Bản nháp vẫn được giữ; hãy thử lại.',
      )
    } finally {
      setReloading(false)
    }
  }

  function assigneeLabel(
    name: string | null | undefined,
    speakerId: string | null | undefined,
  ) {
    return (
      name ||
      meeting.speakers.find((speaker) => speaker.id === speakerId)?.name ||
      (speakerId ? 'Người nói đã được gán (chưa có tên)' : 'Chưa giao')
    )
  }

  function currentPreview() {
    if (!resumeItem || resumeItem.id !== editing) return null
    const SectionHeading = conflict ? 'h3' : 'h2'
    const VersionHeading = conflict ? 'h4' : 'h3'
    return (
      <section className="note-section" aria-label="Bản công việc hiện tại">
        <SectionHeading>Đối chiếu trước khi tiếp tục</SectionHeading>
        <p>
          Phiên bản {resumeItem.version}. Chỉ xác nhận khi bạn muốn tiếp tục
          dùng bản nháp.
        </p>
        <VersionHeading>Bản hiện tại</VersionHeading>
        <p>{resumeItem.description}</p>
        <dl>
          <dt>Người phụ trách</dt>
          <dd>
            {assigneeLabel(
              resumeItem.assignee_name,
              resumeItem.assignee_speaker_id,
            )}
          </dd>
          <dt>Hạn</dt>
          <dd>
            {resumeItem.due_date
              ? formatDate(resumeItem.due_date)
              : 'Chưa có hạn'}
          </dd>
        </dl>
        <VersionHeading>Bản nháp của bạn</VersionHeading>
        <p>{draft.description}</p>
        <dl>
          <dt>Người phụ trách</dt>
          <dd>{assigneeLabel(draft.assigneeName, draft.speakerId)}</dd>
          <dt>Hạn</dt>
          <dd>{draft.dueDate ? formatDate(draft.dueDate) : 'Chưa có hạn'}</dd>
        </dl>
        <p>
          Giữ nội dung nháp. Nếu bạn chưa đổi người phụ trách, giữ phân công của
          bản hiện tại. Vẫn cần bấm Lưu công việc riêng để gửi.
        </p>
        <button
          onClick={() => {
            // Chỉ giữ phân công mới khi người dùng chưa đổi trường này trong nháp.
            if (
              editingItem &&
              draft.assigneeName === (editingItem.assignee_name ?? '') &&
              draft.speakerId === (editingItem.assignee_speaker_id ?? '')
            ) {
              setDraft((previous) => ({
                ...previous,
                assigneeName: resumeItem.assignee_name ?? '',
                speakerId: resumeItem.assignee_speaker_id ?? '',
              }))
            }
            setEditingItem((previous) =>
              previous?.id === resumeItem.id
                ? { ...previous, ...resumeItem }
                : previous,
            )
            setResumeItem(null)
            setConflict(false)
            setRecoverable(false)
          }}
        >
          Tiếp tục với bản nháp
        </button>
      </section>
    )
  }

  function reloadButton() {
    return (
      <button disabled={reloading} onClick={() => void reloadTasks()}>
        Tải lại danh sách công việc
      </button>
    )
  }

  async function create() {
    if (!validate() || busy) return
    returnFocus.current =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null
    setBusy(true)
    setError('')
    try {
      await createActionItem(meeting.id, {
        description: draft.description.trim(),
        assignee_name: draft.assigneeName.trim() || null,
        assignee_speaker_id: draft.speakerId || null,
        due_date: draft.dueDate || null,
        status: 'open',
      })
      void queryClient.invalidateQueries({ queryKey: ['edits', meeting.id] })
      await queryClient.invalidateQueries({ queryKey })
      setDraft(draftFrom())
    } catch (cause) {
      showError(cause)
    } finally {
      setBusy(false)
    }
  }

  async function update(item: ActionItemData) {
    if (!validate() || busy) return
    returnFocus.current =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null
    setBusy(true)
    setError('')
    try {
      await patchActionItem(meeting.id, item.id, {
        description: draft.description.trim(),
        assignee_name: draft.assigneeName.trim() || null,
        assignee_speaker_id: draft.speakerId || null,
        due_date: draft.dueDate || null,
        version:
          editingItem?.id === item.id ? editingItem.version : item.version,
      })
      void queryClient.invalidateQueries({ queryKey: ['edits', meeting.id] })
      await queryClient.invalidateQueries({ queryKey })
      closeDraft()
    } catch (cause) {
      showError(cause)
    } finally {
      setBusy(false)
    }
  }

  async function toggle(item: ActionItemData) {
    if (busy) return
    returnFocus.current =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null
    setBusy(true)
    setError('')
    try {
      await patchActionItem(meeting.id, item.id, {
        status: item.status === 'done' ? 'open' : 'done',
        version: item.version,
      })
      void queryClient.invalidateQueries({ queryKey: ['edits', meeting.id] })
      await queryClient.invalidateQueries({ queryKey })
    } catch (cause) {
      showError(cause)
    } finally {
      setBusy(false)
    }
  }

  async function remove(item: ActionItemData) {
    if (!window.confirm('Xóa công việc này?') || busy) return
    returnFocus.current =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null
    setBusy(true)
    setError('')
    try {
      await deleteActionItem(meeting.id, item.id, item.version)
      void queryClient.invalidateQueries({ queryKey: ['edits', meeting.id] })
      await queryClient.invalidateQueries({ queryKey })
    } catch (cause) {
      showError(cause)
    } finally {
      setBusy(false)
    }
  }

  function fields(prefix: string) {
    return (
      <>
        <input
          disabled={busy}
          aria-label={`${prefix} nội dung`}
          maxLength={TASK_DESCRIPTION_MAX_LENGTH}
          placeholder="Mô tả công việc"
          value={draft.description}
          onChange={(event) =>
            setDraft({ ...draft, description: event.target.value })
          }
        />
        <select
          disabled={busy}
          aria-label={`${prefix} người nói`}
          value={draft.speakerId}
          onChange={(event) => {
            const speaker = meeting.speakers.find(
              (item) => item.id === event.target.value,
            )
            setDraft({
              ...draft,
              speakerId: speaker?.id ?? '',
              assigneeName: speaker?.name ?? draft.assigneeName,
            })
          }}
        >
          <option value="">Nhập tự do / chưa giao</option>
          {meeting.speakers.map((speaker) => (
            <option key={speaker.id} value={speaker.id}>
              {speaker.name}
            </option>
          ))}
        </select>
        <input
          disabled={busy}
          aria-label={`${prefix} người phụ trách`}
          maxLength={TASK_ASSIGNEE_NAME_MAX_LENGTH}
          placeholder="Chưa giao"
          value={draft.assigneeName}
          onChange={(event) =>
            setDraft({
              ...draft,
              assigneeName: event.target.value,
              speakerId: '',
            })
          }
        />
        <input
          disabled={busy}
          aria-label={`${prefix} hạn`}
          type="date"
          value={draft.dueDate}
          onChange={(event) =>
            setDraft({ ...draft, dueDate: event.target.value })
          }
        />
      </>
    )
  }

  if (query.isPending) return <div role="status">Đang tải công việc…</div>
  if (query.isError)
    return (
      <div role="alert">
        <p>Không tải được công việc.</p>
        <button
          type="button"
          disabled={query.isFetching}
          onClick={() => void query.refetch()}
        >
          Thử lại
        </button>
      </div>
    )

  const items = query.data.items ?? []
  return (
    <>
      <div className="phone-only tasks-progress">
        <strong>
          Đã xong {items.filter((item) => item.status === 'done').length}/
          {items.length}
        </strong>
        <progress
          max={items.length || 1}
          value={items.filter((item) => item.status === 'done').length}
          aria-label="Tiến độ công việc"
        />
      </div>
      <div className="notes-status">
        {items.filter((item) => item.status === 'open').length} việc cần làm ·{' '}
        {items.filter((item) => item.status === 'done').length} hoàn thành
      </div>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      {reloadError && !conflict && <p role="alert">{reloadError}</p>}
      {recoverable && !conflict && reloadButton()}
      {conflict && (
        <Dialog
          title="Công việc đã thay đổi"
          returnFocusRef={returnFocus}
          onClose={() => setConflict(false)}
        >
          <p>Công việc đã thay đổi ở nơi khác. Bản nháp vẫn được giữ.</p>
          {currentPreview()}
          {reloadButton()}
          {reloadError && <p role="alert">{reloadError}</p>}
          <button onClick={() => setConflict(false)}>Để sau</button>
        </Dialog>
      )}
      {!conflict && currentPreview()}
      <div className="tasks">
        {items.map((item) => (
          <div
            className={`task ${item.status === 'done' ? 'done' : ''}`}
            key={item.id}
          >
            <input
              type="checkbox"
              aria-label={`Hoàn thành: ${item.description}`}
              checked={item.status === 'done'}
              disabled={busy}
              onChange={() => void toggle(item)}
            />
            <div className="task-body">
              {editing === item.id ? (
                <form
                  onSubmit={(event) => {
                    event.preventDefault()
                    void update(item)
                  }}
                >
                  {fields('Sửa')}
                  <button
                    className="button primary"
                    type="submit"
                    disabled={busy}
                  >
                    Lưu công việc
                  </button>
                  <button
                    className="button secondary"
                    type="button"
                    disabled={busy}
                    onClick={closeDraft}
                  >
                    Hủy
                  </button>
                </form>
              ) : (
                <>
                  <strong>{item.description}</strong>
                  <div className="task-meta">
                    <span>
                      {assigneeLabel(
                        item.assignee_name,
                        item.assignee_speaker_id,
                      )}
                    </span>
                    <span>
                      {item.due_date
                        ? formatDate(item.due_date)
                        : 'Chưa có hạn'}
                    </span>
                    {item.due_date_text && (
                      <span>Gốc: {item.due_date_text}</span>
                    )}
                    <span>{item.source === 'ai' ? 'AI' : 'Tự thêm'}</span>
                    {item.needs_review && <span>Cần kiểm tra</span>}
                    {item.is_edited && <span>Đã sửa</span>}
                  </div>
                  <EvidenceLinks
                    ids={item.evidence_segment_ids}
                    segments={meeting.segments}
                    onSeek={onSeek}
                  />
                  <button
                    className="button quiet small"
                    disabled={busy}
                    aria-label={`Sửa công việc ${item.id}`}
                    onClick={() => {
                      if (
                        JSON.stringify(draft) !==
                          JSON.stringify(
                            draftFrom(
                              editing ? (editingItem ?? undefined) : undefined,
                            ),
                          ) &&
                        !window.confirm(
                          'Bỏ bản nháp chưa lưu để sửa công việc khác?',
                        )
                      )
                        return
                      setEditing(item.id)
                      setEditingItem(item)
                      setResumeItem(null)
                      setRecoverable(false)
                      setReloadError('')
                      setDraft(draftFrom(item))
                      setError('')
                    }}
                  >
                    Sửa
                  </button>
                  <button
                    className="button quiet small"
                    disabled={busy}
                    aria-label={`Xóa công việc ${item.id}`}
                    onClick={() => void remove(item)}
                  >
                    Xóa
                  </button>
                </>
              )}
            </div>
          </div>
        ))}
      </div>
      {editing && !items.some((item) => item.id === editing) && (
        <section className="note-section" aria-label="Bản nháp từ công việc cũ">
          <h3>Công việc cũ đã được thay</h3>
          <p>
            Chép lại bản nháp nếu cần. Nội dung này chưa được lưu và không tự áp
            lên công việc mới.
          </p>
          <textarea
            className="summary-editor"
            aria-label="Bản nháp công việc cũ"
            readOnly
            value={draft.description}
          />
          <p>
            Người phụ trách:{' '}
            {assigneeLabel(draft.assigneeName, draft.speakerId)} · Hạn:{' '}
            {draft.dueDate || 'Chưa có hạn'}
          </p>
          <button onClick={closeDraft}>Đóng bản nháp cũ</button>
        </section>
      )}
      {!editing && (
        <form
          className="add-task"
          onSubmit={(event) => {
            event.preventDefault()
            void create()
          }}
        >
          {fields('Thêm')}
          <button className="button secondary" type="submit" disabled={busy}>
            Thêm công việc
          </button>
        </form>
      )}
    </>
  )
}

export function RemoteTasks(props: {
  meeting: Meeting
  onSeek: (seconds: number) => void
  readOnly?: boolean
}) {
  return props.readOnly ? (
    <ReadOnlyTasks meeting={props.meeting} onSeek={props.onSeek} />
  ) : (
    <EditableRemoteTasks {...props} />
  )
}
