import { setupServer } from 'msw/node'
import { beforeAll, afterAll, expect, it } from 'vitest'
import { sharedMeetingHandlers } from './sharedMeeting'
import shared from '../../../contracts/fixtures/api/meeting_list_shared.json'
const server = setupServer(...sharedMeetingHandlers)
const url = 'http://localhost/api/v1/meetings/' + shared.items[0].id
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterAll(() => server.close())
it.each([
  ['txt', 'text/plain'],
  ['md', 'text/markdown'],
  ['json', 'application/json'],
  ['pdf', 'application/pdf'],
])(
  'FE-21: viewer mock exports %s with the correct body and filename',
  async (format, mime) => {
    const response = await fetch(
      url + '/export?format=' + format + '&variant=current',
    )
    expect(response.status).toBe(200)
    expect(response.headers.get('Content-Type')).toContain(mime)
    expect(response.headers.get('Content-Disposition')).toContain(
      'bien-ban.' + format,
    )
    const content = await response.text()
    if (format === 'pdf') expect(content).toMatch(/^%PDF-/)
    else if (format === 'json') {
      const data = JSON.parse(content)
      expect(data.meeting.id).toBe(shared.items[0].id)
      expect(data.segments.length).toBeGreaterThan(0)
      expect(data.segments[0]).not.toHaveProperty('ai_text')
      expect(data).not.toHaveProperty('ai_content')
    } else {
      expect(content).toContain(shared.items[0].title)
      expect(content).not.toMatch(/^\{/)
    }
  },
)
it('FE-21: viewer mock blocks AI export and rejects unsupported formats', async () => {
  expect((await fetch(url + '/export?variant=ai_original')).status).toBe(403)
  expect((await fetch(url + '/export?format=exe')).status).toBe(422)
})
