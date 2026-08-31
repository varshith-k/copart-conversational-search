import { useCallback, useEffect, useState } from 'react'
import { ApiError, api } from './api'
import { Conversation } from './components/Conversation'
import { ExportNotice } from './components/ExportNotice'
import { FilterChips } from './components/FilterChips'
import { Results } from './components/Results'
import type {
  ChatMessage,
  FilterChip,
  Health,
  InventoryMeta,
  RelaxationSuggestion,
  SortOrder,
  TurnResponse,
  Vehicle,
} from './types'

const PAGE_SIZE = 12

const GREETING: ChatMessage = {
  role: 'assistant',
  text:
    'Tell me what you\'re looking for and refine it as we go — I keep your ' +
    'criteria between turns until you change or drop them.',
}

export default function App() {
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [meta, setMeta] = useState<InventoryMeta | null>(null)
  const [health, setHealth] = useState<Health | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([GREETING])
  const [chips, setChips] = useState<FilterChip[]>([])
  const [vehicles, setVehicles] = useState<Vehicle[]>([])
  const [suggestions, setSuggestions] = useState<RelaxationSuggestion[]>([])
  const [total, setTotal] = useState(0)
  const [hasMore, setHasMore] = useState(false)
  const [sort, setSort] = useState<SortOrder>('relevance')
  const [pending, setPending] = useState(false)
  const [loadingMore, setLoadingMore] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const applyTurn = useCallback((turn: TurnResponse) => {
    setChips(turn.chips)
    setVehicles(turn.vehicles)
    setTotal(turn.total)
    setHasMore(turn.has_more)
    setSuggestions(turn.suggestions)
  }, [])

  useEffect(() => {
    let cancelled = false
    async function start() {
      try {
        const [conversation, inventory, status] = await Promise.all([
          api.startConversation(),
          api.meta(),
          api.health(),
        ])
        if (cancelled) return
        setConversationId(conversation.conversation_id)
        setMeta(inventory)
        setHealth(status)
      } catch (cause) {
        if (!cancelled) setError(describe(cause))
      }
    }
    void start()
    return () => {
      cancelled = true
    }
  }, [])

  async function send(message: string) {
    if (!conversationId) return
    setMessages((previous) => [...previous, { role: 'user', text: message }])
    setPending(true)
    setError(null)
    try {
      const turn = await api.sendMessage(conversationId, message, PAGE_SIZE)
      applyTurn(turn)
      setSort('relevance')
      setMessages((previous) => [...previous, { role: 'assistant', text: turn.reply }])
    } catch (cause) {
      setError(describe(cause))
    } finally {
      setPending(false)
    }
  }

  async function removeFilter(group: string) {
    if (!conversationId) return
    setPending(true)
    setError(null)
    try {
      const turn = await api.removeFilter(conversationId, group)
      applyTurn(turn)
      setMessages((previous) => [...previous, { role: 'assistant', text: turn.reply }])
    } catch (cause) {
      setError(describe(cause))
    } finally {
      setPending(false)
    }
  }

  async function reset() {
    if (!conversationId) return
    setPending(true)
    setError(null)
    try {
      await api.reset(conversationId)
      setChips([])
      setVehicles([])
      setTotal(0)
      setHasMore(false)
      setSuggestions([])
      setSort('relevance')
      setMessages([GREETING])
    } catch (cause) {
      setError(describe(cause))
    } finally {
      setPending(false)
    }
  }

  async function changeSort(next: SortOrder) {
    if (!conversationId) return
    setSort(next)
    setPending(true)
    try {
      applyTurn(await api.results(conversationId, PAGE_SIZE, 0, next))
    } catch (cause) {
      setError(describe(cause))
    } finally {
      setPending(false)
    }
  }

  async function loadMore() {
    if (!conversationId) return
    setLoadingMore(true)
    try {
      const turn = await api.results(conversationId, PAGE_SIZE, vehicles.length, sort)
      setVehicles((previous) => [...previous, ...turn.vehicles])
      setHasMore(turn.has_more)
    } catch (cause) {
      setError(describe(cause))
    } finally {
      setLoadingMore(false)
    }
  }

  return (
    <div className="app">
      <header className="topbar">
        <div>
          <h1>Copart Conversational Search</h1>
          <p className="subtitle">
            {meta
              ? `${meta.total_lots.toLocaleString()} real Copart lots`
              : 'Loading inventory…'}
            {health && ` · ${health.extractor === 'llm' ? 'LLM' : 'rule-based'} parser`}
          </p>
        </div>
      </header>

      {error && (
        <div className="banner error" role="alert">
          {error}
        </div>
      )}

      {meta && <ExportNotice meta={meta} />}

      <main className="layout">
        <Conversation
          messages={messages}
          pending={pending}
          onSend={send}
          onReset={reset}
        />

        <div className="right">
          <div className="filters" aria-label="Active filters">
            <h2>Active filters</h2>
            <FilterChips chips={chips} onRemove={removeFilter} disabled={pending} />
          </div>

          <Results
            vehicles={vehicles}
            total={total}
            hasMore={hasMore}
            pending={pending}
            loadingMore={loadingMore}
            sort={sort}
            suggestions={suggestions}
            onSortChange={changeSort}
            onLoadMore={loadMore}
            onRelax={removeFilter}
          />
        </div>
      </main>
    </div>
  )
}

function describe(cause: unknown): string {
  if (cause instanceof ApiError) return cause.message
  return 'Something went wrong. Please try again.'
}
