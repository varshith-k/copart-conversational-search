import type {
  ConversationResponse,
  Health,
  InventoryMeta,
  SortOrder,
  TurnResponse,
} from './types'

const BASE = '/api'

/** Error carrying the backend's message so the UI can show something useful. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${BASE}${path}`, {
      headers: { 'Content-Type': 'application/json' },
      ...init,
    })
  } catch {
    throw new ApiError('Could not reach the search API. Is the backend running?', 0)
  }

  if (!response.ok) {
    throw new ApiError(await readErrorDetail(response), response.status)
  }
  return (await response.json()) as T
}

async function readErrorDetail(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown }
    if (typeof body.detail === 'string') return body.detail
    if (Array.isArray(body.detail) && body.detail.length > 0) {
      const first = body.detail[0] as { msg?: string }
      if (first.msg) return first.msg
    }
  } catch {
    /* fall through to the generic message */
  }
  return `Request failed (${response.status})`
}

export const api = {
  health: () => request<Health>('/health'),

  meta: () => request<InventoryMeta>('/meta/inventory'),

  startConversation: () =>
    request<ConversationResponse>('/conversations', { method: 'POST' }),

  sendMessage: (conversationId: string, message: string, limit: number) =>
    request<TurnResponse>(`/conversations/${conversationId}/messages`, {
      method: 'POST',
      body: JSON.stringify({ message, limit }),
    }),

  removeFilter: (conversationId: string, group: string) =>
    request<TurnResponse>(`/conversations/${conversationId}/filters/${group}`, {
      method: 'DELETE',
    }),

  results: (conversationId: string, limit: number, offset: number, sort: SortOrder) =>
    request<TurnResponse>(
      `/conversations/${conversationId}/results?limit=${limit}&offset=${offset}&sort=${sort}`,
    ),

  reset: (conversationId: string) =>
    request<ConversationResponse>(`/conversations/${conversationId}/reset`, {
      method: 'POST',
    }),
}
