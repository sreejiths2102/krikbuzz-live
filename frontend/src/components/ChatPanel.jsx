import { useEffect, useRef, useState } from 'react'
import { sendChat } from '../api/client'

function formatTimestamp(isoString) {
  if (!isoString) return ''
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

export default function ChatPanel({
  matchId,
  messages = [],
  user = null,
  onOpenAuth,
}) {
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const [errorState, setErrorState] = useState(null)
  const [cooldownSeconds, setCooldownSeconds] = useState(0)

  const bottomRef = useRef(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages.length])

  useEffect(() => {
    if (cooldownSeconds <= 0) return undefined
    const timer = window.setTimeout(() => {
      setCooldownSeconds((prev) => Math.max(0, prev - 1))
    }, 1000)
    return () => window.clearTimeout(timer)
  }, [cooldownSeconds])

  const handleSubmit = async (event) => {
    event.preventDefault()
    if (!user) {
      onOpenAuth?.()
      return
    }

    const trimmed = text.trim()
    if (!trimmed || sending || cooldownSeconds > 0) return

    setSending(true)
    setErrorState(null)

    try {
      await sendChat(matchId, trimmed)
      setText('')
    } catch (err) {
      if (err?.status === 401) {
        onOpenAuth?.()
        setErrorState({
          kind: 'generic',
          text: 'Your session expired. Please sign in again to chat.',
        })
      } else if (err?.status === 422) {
        // Keep the user's text intact so they can edit and retry easily.
        setErrorState({
          kind: 'moderation',
          text: err.message || 'Message blocked by moderation. Please rephrase and try again.',
        })
      } else if (err?.status === 429) {
        const wait = err.retryAfter && err.retryAfter > 0 ? Math.min(10, Math.ceil(err.retryAfter)) : 4
        setCooldownSeconds(wait)
        setErrorState({
          kind: 'ratelimit',
          text: 'Slow down — max 5 messages per 10 seconds.',
        })
      } else {
        setErrorState({
          kind: 'generic',
          text: err?.message || 'Failed to send message. Please try again.',
        })
      }
    } finally {
      setSending(false)
    }
  }

  return (
    <section
      aria-labelledby="chat-heading"
      className="flex flex-col overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/90 shadow-lg shadow-black/20"
    >
      <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
        <div>
          <h2 id="chat-heading" className="text-base font-bold text-white">
            Fan Chat
          </h2>
          <p className="text-[11px] text-slate-400">
            AI-moderated live room · max 5 msgs / 10s
          </p>
        </div>
        <span className="rounded-full border border-slate-700 bg-slate-950 px-2.5 py-0.5 font-mono text-[11px] text-slate-300 tabular-nums">
          {messages.length}
        </span>
      </div>

      {/* Message Feed */}
      <div
        role="log"
        aria-live="polite"
        aria-label="Fan chat messages"
        className="max-h-[52vh] min-h-[240px] flex-1 space-y-2.5 overflow-y-auto px-3 py-3 sm:px-4"
      >
        {messages.length === 0 ? (
          <div className="flex h-full min-h-[180px] flex-col items-center justify-center rounded-xl border border-dashed border-slate-700 bg-slate-950/50 px-4 py-8 text-center">
            <p className="text-sm font-medium text-slate-200">No messages yet</p>
            <p className="mt-1 text-xs text-slate-400">
              Start the chatter — cheer a boundary or call the next wicket!
            </p>
          </div>
        ) : (
          messages.map((msg) => {
            const isMine = Boolean(user?.id && msg.user_id === user.id)
            return (
              <div
                key={msg.id}
                className={`rounded-xl border px-3 py-2 ${
                  isMine
                    ? 'ml-6 border-emerald-500/30 bg-emerald-500/10'
                    : 'mr-6 border-slate-800 bg-slate-950/80'
                }`}
              >
                <div className="flex items-baseline justify-between gap-2">
                  <span className={`truncate text-xs font-semibold ${isMine ? 'text-emerald-300' : 'text-sky-300'}`}>
                    {msg.user_name || 'Fan'}
                    {isMine && (
                      <span className="ml-1.5 text-[10px] font-bold text-emerald-400/90 uppercase">
                        You
                      </span>
                    )}
                  </span>
                  <span className="shrink-0 font-mono text-[10px] text-slate-500 tabular-nums">
                    {formatTimestamp(msg.created_at)}
                  </span>
                </div>
                <p className="mt-1 break-words text-xs leading-relaxed text-slate-100 sm:text-sm">
                  {msg.text}
                </p>
              </div>
            )
          })
        )}
        <div ref={bottomRef} />
      </div>

      {/* Inline error / moderation / rate-limit banners */}
      {errorState && (
        <div
          role="alert"
          className={`mx-3 mb-2 rounded-lg border px-3 py-2 text-xs font-medium sm:mx-4 ${
            errorState.kind === 'ratelimit'
              ? 'border-amber-500/40 bg-amber-500/15 text-amber-200'
              : 'border-rose-500/40 bg-rose-500/15 text-rose-200'
          }`}
        >
          {errorState.text}
          {errorState.kind === 'moderation' && (
            <span className="mt-0.5 block font-normal text-rose-200/80">
              Edit your message below and try again.
            </span>
          )}
        </div>
      )}

      {/* Sticky bottom composer */}
      <div className="sticky bottom-0 border-t border-slate-800 bg-slate-950/95 p-3 backdrop-blur">
        {!user ? (
          <button
            type="button"
            onClick={onOpenAuth}
            className="w-full rounded-xl bg-emerald-500 py-2.5 text-sm font-bold text-slate-950 transition hover:bg-emerald-400 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-400"
          >
            Log in to chat
          </button>
        ) : (
          <form onSubmit={handleSubmit} className="flex items-center gap-2">
            <label htmlFor="chat-message-input" className="sr-only">
              Write a fan chat message
            </label>
            <input
              id="chat-message-input"
              type="text"
              maxLength={500}
              value={text}
              onChange={(e) => {
                setText(e.target.value)
                if (errorState?.kind === 'moderation') {
                  setErrorState(null)
                }
              }}
              placeholder="Say something about the match..."
              className="min-w-0 flex-1 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2.5 text-sm text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
            />
            <button
              type="submit"
              disabled={sending || cooldownSeconds > 0 || !text.trim()}
              className="shrink-0 rounded-xl bg-emerald-500 px-4 py-2.5 text-sm font-bold text-slate-950 transition hover:bg-emerald-400 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {cooldownSeconds > 0
                ? `${cooldownSeconds}s`
                : sending
                  ? '...'
                  : 'Send'}
            </button>
          </form>
        )}
      </div>
    </section>
  )
}
