import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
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
function setup(items: MeetingList['items']) {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: Infinity, staleTime: Infinity },
    },
  })
  clients.push(client)
  client.setQueryData(['me'], user)
  client.setQueryData(['meetings', 1, undefined, '', 'owned'], {
    ...fixture,
    items,
    total: items.length,
    page_size: 20,
  })
  server.use(
    http.get('*/api/v1/meetings', () =>
      HttpResponse.json({
        ...fixture,
        items,
        total: items.length,
        page_size: 20,
      }),
    ),
  )
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <DemoStore>
          <MeetingListPage />
        </DemoStore>
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return client
}
const items = Array.from({ length: 20 }, (_, index) => ({
  ...fixture.items[0],
  id: `meeting-${index}`,
  title: `Cuộc họp số ${index + 1}`,
  status: 'ready',
  latest_job_status: index === 2 ? 'running' : 'succeeded',
})) as MeetingList['items']

it('FE-16: one live region for twenty rows announces a finished rerun once', async () => {
  const client = setup(items)
  await screen.findByText(items[2].title)
  expect(screen.getAllByRole('status')).toHaveLength(1)
  const live = screen.getByRole('status')
  expect(live).toHaveAttribute('aria-live', 'polite')
  expect(live).toBeEmptyDOMElement()
  const changes: string[] = []
  const observer = new MutationObserver(() =>
    changes.push(live.textContent ?? ''),
  )
  observer.observe(live, {
    childList: true,
    subtree: true,
    characterData: true,
  })
  try {
    server.use(
      http.get('*/api/v1/meetings', () =>
        HttpResponse.json({
          ...fixture,
          items: items.map((item) => ({
            ...item,
            latest_job_status: 'succeeded',
          })),
          total: 20,
          page_size: 20,
        }),
      ),
    )
    await act(async () => {
      await client.refetchQueries({ queryKey: ['meetings'] })
    })
    await waitFor(() =>
      expect(live).toHaveTextContent('Cuộc họp số 3 đã xử lý lại xong.'),
    )
    await act(async () => {
      await client.refetchQueries({ queryKey: ['meetings'] })
    })
    expect(changes).toEqual(['Cuộc họp số 3 đã xử lý lại xong.'])
    expect(screen.getAllByRole('status')).toHaveLength(1)
  } finally {
    observer.disconnect()
  }
})

it('FE-16: unchanged rows do not announce a completion', async () => {
  setup(items)
  await screen.findByText(items[0].title)
  expect(screen.getAllByRole('status')).toHaveLength(1)
  expect(screen.getByRole('status')).toBeEmptyDOMElement()
})

it('FE-16/20: keyboard focus stays on the third row during polling and completion', async () => {
  vi.useFakeTimers()
  setup(items)
  let ended = false,
    reads = 0
  server.use(
    http.get('*/api/v1/meetings', () => {
      reads++
      return HttpResponse.json({
        ...fixture,
        items: items.map((item) => ({
          ...item,
          latest_job_status: ended ? 'succeeded' : item.latest_job_status,
        })),
        total: 20,
        page_size: 20,
      })
    }),
  )
  const row = screen.getByRole('link', {
    name: /^Cuộc họp số 3.*Đang xử lý lại$/,
  })
  row.focus()
  expect(row).toHaveFocus()
  await act(() => vi.advanceTimersByTimeAsync(5100))
  expect(reads).toBe(1)
  expect(row).toHaveFocus()
  ended = true
  await act(() => vi.advanceTimersByTimeAsync(5100))
  expect(reads).toBe(2)
  expect(row).toHaveAccessibleName(/Đã hoàn thành/)
  expect(row).toHaveFocus()
  await act(() => vi.advanceTimersByTimeAsync(15000))
  expect(reads).toBe(2)
  expect(row).toHaveFocus()
})

it('FE-16: another rerun of the same meeting announces its next completion too', async () => {
  const client = setup(items)
  let status = 'succeeded'
  server.use(
    http.get('*/api/v1/meetings', () =>
      HttpResponse.json({
        ...fixture,
        items: items.map((item) => ({
          ...item,
          latest_job_status:
            item.id === items[2].id ? status : item.latest_job_status,
        })),
        total: 20,
        page_size: 20,
      }),
    ),
  )
  const live = screen.getByRole('status')
  await act(async () => {
    await client.refetchQueries({ queryKey: ['meetings'] })
  })
  await waitFor(() =>
    expect(live).toHaveTextContent('Cuộc họp số 3 đã xử lý lại xong.'),
  )
  status = 'running'
  await act(async () => {
    await client.refetchQueries({ queryKey: ['meetings'] })
  })
  await waitFor(() => expect(live).toBeEmptyDOMElement())
  status = 'succeeded'
  await act(async () => {
    await client.refetchQueries({ queryKey: ['meetings'] })
  })
  await waitFor(() =>
    expect(live).toHaveTextContent('Cuộc họp số 3 đã xử lý lại xong.'),
  )
})
