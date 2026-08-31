import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, api } from '../api'

afterEach(() => {
  vi.unstubAllGlobals()
})

function stubFetch(response: Partial<Response> | Error) {
  const fetchMock =
    response instanceof Error
      ? vi.fn().mockRejectedValue(response)
      : vi.fn().mockResolvedValue(response as Response)
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

describe('api error handling', () => {
  it('surfaces the backend detail message', async () => {
    stubFetch({
      ok: false,
      status: 404,
      json: async () => ({ detail: 'Unknown or expired conversation.' }),
    })

    await expect(api.meta()).rejects.toThrow('Unknown or expired conversation.')
  })

  it('surfaces the first validation error from FastAPI', async () => {
    stubFetch({
      ok: false,
      status: 422,
      json: async () => ({ detail: [{ msg: 'String should have at most 500 characters' }] }),
    })

    await expect(api.meta()).rejects.toThrow('String should have at most 500 characters')
  })

  it('reports an unreachable backend rather than a bare network error', async () => {
    stubFetch(new TypeError('Failed to fetch'))

    await expect(api.meta()).rejects.toThrow(/Could not reach the search API/)
  })

  it('tags errors with the HTTP status', async () => {
    stubFetch({ ok: false, status: 500, json: async () => ({}) })

    await expect(api.meta()).rejects.toMatchObject({
      name: 'ApiError',
      status: 500,
    })
  })

  it('sends the message body a turn expects', async () => {
    const fetchMock = stubFetch({ ok: true, status: 200, json: async () => ({}) })
    await api.sendMessage('abc', 'under 20k', 12)

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('/api/conversations/abc/messages')
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body as string)).toEqual({ message: 'under 20k', limit: 12 })
  })
})

describe('ApiError', () => {
  it('keeps its status for callers that branch on it', () => {
    expect(new ApiError('nope', 404).status).toBe(404)
  })
})
