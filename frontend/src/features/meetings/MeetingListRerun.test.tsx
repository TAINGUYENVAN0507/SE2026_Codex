import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, render, screen, within } from '@testing-library/react'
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
    expect(row).toHaveAccessibleDescription(label)
    if (label === 'Đang xử lý lại')
      expect(within(row).queryByText('Đã hoàn thành')).not.toBeInTheDocument()
  },
)

it('FE-20: polls a ready rerun and stops once its job succeeds', async () => {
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
  await advance(15000)
  expect(reads).toBe(3)
})
