import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, expect, it, vi } from 'vitest'
import type { MeetingList } from '../../api/client'
import { MeetingListPage } from '../../pages/MeetingListPage'
import { DemoStore } from './DemoStore'
import user from '../../../../contracts/fixtures/api/user_me.json'
import fixture from '../../../../contracts/fixtures/api/meeting_list.json'

const server = setupServer()
const clients: QueryClient[] = []
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(async () => {
  cleanup()
  for (const client of clients.splice(0)) {
    await client.cancelQueries()
    client.clear()
  }
  server.resetHandlers()
  vi.useRealTimers()
})
afterAll(() => server.close())
function setup(item: MeetingList['items'][number]) {
  server.use(
    http.get('*/api/v1/meetings', () =>
      HttpResponse.json({ ...fixture, items: [item] }),
    ),
  )
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  })
  clients.push(client)
  client.setQueryData(['me'], user)
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <DemoStore>
          <MeetingListPage />
        </DemoStore>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}
it.each([
  ['ready', 'running', 'Đang xử lý lại'],
  ['partial', 'queued', 'Đang xử lý lại'],
  ['partial', 'retry_scheduled', 'Đang xử lý lại'],
  ['ready', 'succeeded', 'Đã hoàn thành'],
  ['ready', null, 'Đã hoàn thành'],
  ['queued', 'queued', 'Chờ xử lý'],
  ['processing', 'running', 'Đang xử lý'],
  ['failed', 'failed', 'Xử lý lỗi'],
  ['partial', 'failed', 'Hoàn thành một phần'],
] as const)(
  'FE-20: list %s + job %s shows %s',
  async (status, jobStatus, label) => {
    const item = {
      ...fixture.items[0],
      status,
      latest_job_status: jobStatus,
    } as MeetingList['items'][number]
    setup(item)
    const row = await screen.findByRole('link', {
      name: new RegExp(item.title),
    })
    expect(within(row).getByText(label)).toBeVisible()
    expect(row).toHaveAccessibleName(new RegExp(`${item.title}.*${label}`))
    expect(row).toHaveAccessibleDescription('')
    expect(row).not.toHaveAttribute('aria-describedby')
    expect(row).toHaveAccessibleName(
      new RegExp(`^(?!.*${label}.*${label}).*${label}.*$`),
    )
    if (label === 'Đang xử lý lại')
      expect(within(row).queryByText('Đã hoàn thành')).not.toBeInTheDocument()
  },
)

it('FE-20: polls a ready rerun every 5 seconds and slows down once its job succeeds', async () => {
  vi.useFakeTimers()
  let ended = false,
    reads = 0
  server.use(
    http.get('*/api/v1/meetings', () => {
      reads++
      return HttpResponse.json({
        ...fixture,
        items: [
          {
            ...fixture.items[0],
            status: 'ready',
            latest_job_status: ended ? 'succeeded' : 'running',
          },
        ],
      })
    }),
  )
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: Infinity } },
  })
  clients.push(client)
  client.setQueryData(['me'], user)
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <DemoStore>
          <MeetingListPage />
        </DemoStore>
      </MemoryRouter>
    </QueryClientProvider>,
  )
  const advance = async (ms: number) =>
    act(async () => {
      await vi.advanceTimersByTimeAsync(ms)
    })
  await advance(100)
  expect(screen.getByText('Đang xử lý lại')).toBeVisible()
  expect(reads).toBe(1)
  await advance(5000)
  expect(reads).toBe(2)
  ended = true
  await advance(5000)
  await advance(100)
  expect(screen.getByText('Đã hoàn thành')).toBeVisible()
  expect(reads).toBe(3)
  await advance(10000)
  expect(reads).toBe(3)
  await advance(5000)
  expect(reads).toBe(4)
})

it('FE-20: processing filter uses meeting status and excludes ready reruns', async () => {
  const base = fixture.items[0] as MeetingList['items'][number]
  const rerun: MeetingList['items'][number] = {
    ...base,
    title: 'Cuộc họp đang chạy lại',
    status: 'ready' as const,
    latest_job_status: 'running' as const,
  }
  const processing: MeetingList['items'][number] = {
    ...base,
    id: '00000000-0000-4000-8000-000000000002',
    title: 'Cuộc họp xử lý lần đầu',
    status: 'processing' as const,
    latest_job_status: 'running' as const,
  }
  const requested: (string | null)[] = []
  setup(rerun)
  server.use(
    http.get('*/api/v1/meetings', ({ request }) => {
      const status = new URL(request.url).searchParams.get('status')
      requested.push(status)
      const items = [rerun, processing].filter(
        (item) => !status || item.status === status,
      )
      return HttpResponse.json({ ...fixture, items, total: items.length })
    }),
  )
  await screen.findByText(rerun.title)
  expect(screen.getByText('Đang xử lý lại')).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: /^Đang xử lý/ }))
  await waitFor(() => {
    expect(requested.at(-1)).toBe('processing')
    expect(screen.queryByText(rerun.title)).not.toBeInTheDocument()
  })
  expect(screen.getByText(processing.title)).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: /^Tất cả/ }))
  expect(await screen.findByText(rerun.title)).toBeVisible()
  expect(screen.getByText('Đang xử lý lại')).toBeVisible()
})
