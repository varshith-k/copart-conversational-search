import { useEffect, useRef, useState } from 'react'
import type { ChatMessage } from '../types'

const SUGGESTIONS = [
  'Show me Toyota Camrys under 120k miles',
  'Actually only 2020 or newer',
  'Include Accords too',
  'Forget the mileage limit and only clean title',
  'Front end damage in Florida, runs and drives',
]

export function Conversation({
  messages,
  pending,
  onSend,
  onReset,
}: {
  messages: ChatMessage[]
  pending: boolean
  onSend: (message: string) => void
  onReset: () => void
}) {
  const [draft, setDraft] = useState('')
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages.length, pending])

  function submit(event: React.FormEvent) {
    event.preventDefault()
    const message = draft.trim()
    if (!message || pending) return
    onSend(message)
    setDraft('')
  }

  return (
    <section className="conversation" aria-label="Conversation">
      <div className="messages">
        {messages.map((message, index) => (
          <div key={index} className={`message ${message.role}`}>
            {message.text}
          </div>
        ))}
        {pending && (
          <div className="message assistant pending" role="status">
            <span className="dot" />
            <span className="dot" />
            <span className="dot" />
          </div>
        )}
        <div ref={endRef} />
      </div>

      {messages.length <= 1 && (
        <div className="starters">
          {SUGGESTIONS.slice(0, 3).map((suggestion) => (
            <button key={suggestion} type="button" onClick={() => onSend(suggestion)}>
              {suggestion}
            </button>
          ))}
        </div>
      )}

      <form className="composer" onSubmit={submit}>
        <input
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          placeholder="Refine your search…"
          aria-label="Message"
          maxLength={500}
        />
        <button type="submit" disabled={pending || draft.trim().length === 0}>
          Send
        </button>
        <button type="button" className="secondary" onClick={onReset} disabled={pending}>
          Reset
        </button>
      </form>
    </section>
  )
}
