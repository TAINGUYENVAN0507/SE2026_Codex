import { randomId } from '../features/native/randomId'
import createClient from 'openapi-fetch'
import { ApiError, parseApiError, toNetworkError } from './errors'
import type { components, paths } from './schema'
import { notifySessionExpired } from './sessionEvents'

// Path trong contract đã có /api/v1 nên bỏ tiền tố đó trước khi ghép base URL.
type ApiV1Paths = {
  [
    Path in keyof paths as Path extends `/api/v1${infer Relative}`
      ? Relative
      : never
  ]: paths[Path]
}

export type MeetingDetail = components['schemas']['MeetingDetailOut']
export type Job = components['schemas']['JobOut']
export type MeetingList = components['schemas']['MeetingListOut']
export type TranscriptData = components['schemas']['TranscriptOut']
export type SpeakerData = components['schemas']['SpeakerOut']
export type SegmentData = components['schemas']['TranscriptSegmentOut']
export type UserSession = components['schemas']['UserMeOut']
export type SummaryData = components['schemas']['SummaryOut']
export type ActionItemData = components['schemas']['ActionItemOut']
export type ActionItemCreate = components['schemas']['ActionItemCreate']
export type ActionItemPatch = components['schemas']['ActionItemPatch']
export type ExportFormat = 'txt' | 'json' | 'md' | 'pdf'
export type ExportVariant = 'current' | 'ai_original'

const client = createClient<ApiV1Paths>({
  baseUrl: new URL('/api/v1', window.location.origin).href,
  credentials: 'include',
  fetch: (...args) => globalThis.fetch(...args),
})

client.use({
  async onResponse({ request, response }) {
    if (
      response.status === 401 &&
      !new URL(request.url).pathname.endsWith('/auth/login')
    )
      notifySessionExpired()
    if (!response.ok) throw await parseApiError(response.clone())
  },
})

async function unwrap<T>(
  request: Promise<{
    data?: T
  }>,
): Promise<T> {
  try {
    const { data } = await request
    if (data === undefined)
      throw new ApiError(
        'UNKNOWN_ERROR',
        'Máy chủ trả về dữ liệu không hợp lệ.',
      )
    return data
  } catch (error) {
    if (error instanceof ApiError) throw error
    if (
      typeof error === 'object' &&
      error !== null &&
      'name' in error &&
      error.name === 'AbortError'
    )
      throw error
    throw toNetworkError()
  }
}

export function getMeeting(id: MeetingDetail['id']): Promise<MeetingDetail> {
  return unwrap(
    client.GET('/meetings/{meeting_id}', {
      params: { path: { meeting_id: id } },
    }),
  )
}

export function patchMeeting(
  id: MeetingDetail['id'],
  patch: components['schemas']['MeetingPatch'],
): Promise<MeetingDetail> {
  return unwrap(
    client.PATCH('/meetings/{meeting_id}', {
      params: { path: { meeting_id: id } },
      body: patch,
    }),
  )
}

export async function deleteMeeting(id: string): Promise<void> {
  try {
    await client.DELETE('/meetings/{meeting_id}', {
      params: { path: { meeting_id: id } },
    })
  } catch (error) {
    if (error instanceof ApiError) throw error
    throw toNetworkError()
  }
}

export function login(email: string, password: string): Promise<UserSession> {
  return unwrap(client.POST('/auth/login', { body: { email, password } }))
}

export function register(
  email: string,
  displayName: string,
  password: string,
): Promise<UserSession> {
  return unwrap(
    client.POST('/auth/register', {
      body: { email, display_name: displayName, password },
    }),
  )
}

export function getConfig(): Promise<components['schemas']['ConfigOut']> {
  return unwrap(client.GET('/config'))
}

export function getMe(): Promise<UserSession> {
  return unwrap(client.GET('/auth/me'))
}

export async function deleteAccount(): Promise<void> {
  try {
    await client.DELETE('/auth/me')
  } catch (error) {
    if (error instanceof ApiError) throw error
    throw toNetworkError()
  }
}

export function listEdits(meetingId: string, page = 1, entityType?: string) {
  return unwrap(
    client.GET('/meetings/{meeting_id}/edits', {
      params: {
        path: { meeting_id: meetingId },
        query: { page, page_size: 10, entity_type: entityType || undefined },
      },
    }),
  )
}

export async function logout(): Promise<void> {
  try {
    await client.POST('/auth/logout')
  } catch (error) {
    if (error instanceof ApiError) throw error
    throw toNetworkError()
  }
}

export function getJob(id: Job['id'], signal?: AbortSignal): Promise<Job> {
  return unwrap(
    client.GET('/jobs/{job_id}', { params: { path: { job_id: id } }, signal }),
  )
}

export function listMeetings(
  page: number,
  status?: MeetingDetail['status'],
  q?: string,
  scope: 'owned' | 'shared' = 'owned',
): Promise<MeetingList> {
  return unwrap(
    client.GET('/meetings', {
      params: { query: { page, status, q: q?.trim() || undefined, scope } },
    }),
  )
}

export function getTranscript(meetingId: string): Promise<TranscriptData> {
  return unwrap(
    client.GET('/meetings/{meeting_id}/transcript', {
      params: { path: { meeting_id: meetingId } },
    }),
  )
}

export async function getMeetingExport(
  meetingId: string,
  format: ExportFormat,
  variant: ExportVariant,
) {
  try {
    const { data, response } = await client.GET(
      '/meetings/{meeting_id}/export',
      {
        params: { path: { meeting_id: meetingId }, query: { format, variant } },
        parseAs: 'blob',
      },
    )
    if (!(data instanceof Blob))
      throw new ApiError('UNKNOWN_ERROR', 'Không tải được file xuất.')
    return {
      blob: data,
      disposition: response.headers.get('Content-Disposition'),
    }
  } catch (error) {
    if (error instanceof ApiError) throw error
    throw toNetworkError()
  }
}

export function patchSpeaker(
  meetingId: string,
  speakerId: string,
  displayName: string,
  version: number,
): Promise<SpeakerData> {
  return unwrap(
    client.PATCH('/meetings/{meeting_id}/speakers/{speaker_id}', {
      params: { path: { meeting_id: meetingId, speaker_id: speakerId } },
      body: { display_name: displayName, version },
    }),
  )
}

export function patchSegment(
  meetingId: string,
  segmentId: string,
  patch: components['schemas']['SegmentPatch'],
): Promise<SegmentData> {
  return unwrap(
    client.PATCH('/meetings/{meeting_id}/segments/{segment_id}', {
      params: { path: { meeting_id: meetingId, segment_id: segmentId } },
      body: patch,
    }),
  )
}

export function getSummary(meetingId: string): Promise<SummaryData> {
  return unwrap(
    client.GET('/meetings/{meeting_id}/summary', {
      params: { path: { meeting_id: meetingId } },
    }),
  )
}

export function putSummary(
  meetingId: string,
  body: components['schemas']['SummaryUpdate'],
): Promise<SummaryData> {
  return unwrap(
    client.PUT('/meetings/{meeting_id}/summary', {
      params: { path: { meeting_id: meetingId } },
      body,
    }),
  )
}

export function retrySummary(meetingId: string): Promise<Job> {
  return unwrap(
    client.POST('/meetings/{meeting_id}/jobs', {
      params: { path: { meeting_id: meetingId } },
      headers: { 'Idempotency-Key': randomId() },
      body: { from_stage: 'summarize' },
    }),
  )
}

export function listActionItems(meetingId: string) {
  return unwrap(
    client.GET('/meetings/{meeting_id}/action-items', {
      params: { path: { meeting_id: meetingId } },
    }),
  )
}

export function createActionItem(meetingId: string, body: ActionItemCreate) {
  return unwrap(
    client.POST('/meetings/{meeting_id}/action-items', {
      params: { path: { meeting_id: meetingId } },
      body,
    }),
  )
}

export function patchActionItem(
  meetingId: string,
  itemId: string,
  body: ActionItemPatch,
) {
  return unwrap(
    client.PATCH('/meetings/{meeting_id}/action-items/{item_id}', {
      params: { path: { meeting_id: meetingId, item_id: itemId } },
      body,
    }),
  )
}

export async function deleteActionItem(
  meetingId: string,
  itemId: string,
  version: number,
): Promise<void> {
  try {
    await client.DELETE('/meetings/{meeting_id}/action-items/{item_id}', {
      params: {
        path: { meeting_id: meetingId, item_id: itemId },
        query: { version },
      },
    })
  } catch (error) {
    if (error instanceof ApiError) throw error
    throw toNetworkError()
  }
}

export type GroupData = components['schemas']['GroupOut']
export type GroupDetail = components['schemas']['GroupDetailOut']
export type MeetingShare = components['schemas']['ShareOut']
export function listGroups() {
  return unwrap(client.GET('/groups'))
}
export function getGroup(id: string) {
  return unwrap(
    client.GET('/groups/{group_id}', { params: { path: { group_id: id } } }),
  )
}
export function createGroup(name: string) {
  return unwrap(client.POST('/groups', { body: { name } }))
}
export function renameGroup(id: string, name: string) {
  return unwrap(
    client.PATCH('/groups/{group_id}', {
      params: { path: { group_id: id } },
      body: { name },
    }),
  )
}
export function addGroupMember(id: string, email: string) {
  return unwrap(
    client.POST('/groups/{group_id}/members', {
      params: { path: { group_id: id } },
      body: { email },
    }),
  )
}
async function noContent(request: Promise<unknown>): Promise<void> {
  try {
    await request
  } catch (error) {
    if (error instanceof ApiError) throw error
    throw toNetworkError()
  }
}
export function deleteGroup(id: string) {
  return noContent(
    client.DELETE('/groups/{group_id}', { params: { path: { group_id: id } } }),
  )
}
export function removeGroupMember(groupId: string, userId: string) {
  return noContent(
    client.DELETE('/groups/{group_id}/members/{user_id}', {
      params: { path: { group_id: groupId, user_id: userId } },
    }),
  )
}
export function listShares(id: string) {
  return unwrap(
    client.GET('/meetings/{meeting_id}/shares', {
      params: { path: { meeting_id: id } },
    }),
  )
}
export function shareMeeting(
  id: string,
  body: components['schemas']['ShareCreate'],
) {
  return unwrap(
    client.POST('/meetings/{meeting_id}/shares', {
      params: { path: { meeting_id: id } },
      body,
    }),
  )
}
export function revokeShare(id: string, shareId: string) {
  return noContent(
    client.DELETE('/meetings/{meeting_id}/shares/{share_id}', {
      params: { path: { meeting_id: id, share_id: shareId } },
    }),
  )
}

export type ConversationData = components['schemas']['ConversationOut']
export type ChatMessage = components['schemas']['MessageOut']
export type ChatMessageCreate = components['schemas']['MessageCreate']
export function listConversations(signal?: AbortSignal) {
  return unwrap(client.GET('/conversations', { signal }))
}
export function createConversation(email: string) {
  return unwrap(client.POST('/conversations', { body: { email } }))
}
export function listConversationMessages(
  id: string,
  query: { after?: number; before?: number; limit?: number } = {},
  signal?: AbortSignal,
) {
  return unwrap(
    client.GET('/conversations/{conversation_id}/messages', {
      params: { path: { conversation_id: id }, query },
      signal,
    }),
  )
}
export function sendConversationMessage(
  id: string,
  body: ChatMessageCreate,
  signal?: AbortSignal,
) {
  return unwrap(
    client.POST('/conversations/{conversation_id}/messages', {
      params: { path: { conversation_id: id } },
      body,
      signal,
    }),
  )
}
export function markConversationRead(
  id: string,
  seq: number,
  signal?: AbortSignal,
) {
  return noContent(
    client.PUT('/conversations/{conversation_id}/read', {
      params: { path: { conversation_id: id } },
      body: { seq },
      signal,
    }),
  )
}
