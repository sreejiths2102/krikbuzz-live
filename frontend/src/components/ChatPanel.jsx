import { useEffect, useRef, useState } from 'react'
import { sendChat } from '../api/client'

function formatTimestamp(isoString) {
  if (!isoString) return ''
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

function SendIcon({ className = 'h-4 w-4' }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      <path d="m22 2-7 20-4-9-9-4Z" />
      <path d="M22 2 11 13" />
    </svg>
  )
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
      className="kb-card flex flex-col overflow-hidden"
    >
      <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
        <div>
          <h2 id="chat-heading" className="text-base font-extrabold text-[#0F172A]">
            Fan Chat
          </h2>
          <p className="text-[11px] font-medium text-[#64748B]">
            AI-moderated live room · max 5 msgs / 10s
          </p>
        </div>
        <span className="tabular-score rounded-full bg-[#DFF6EC] px-2.5 py-0.5 text-xs font-bold text-[#065F46]">
          {messages.length}
        </span>
      </div>

      {/* Message Feed */}
      <div
        role="log"
        aria-live="polite"
        aria-label="Fan chat messages"
        className="max-h-[48vh] min-h-[240px] flex-1 space-y-2.5 overflow-y-auto bg-[#F4F7FA] px-3.5 py-3.5 sm:px-4"
      >
        {messages.length === 0 ? (
          <div className="flex h-full min-h-[180px] flex-col items-center justify-center rounded-2xl bg-white/90 px-4 py-8 text-center">
            <p className="text-sm font-bold text-[#0F172A]">No messages yet</p>
            <p className="mt-1 text-xs text-[#64748B]">
              Start the chatter — cheer a boundary or call the next wicket!
            </p>
          </div>
        ) : (
          messages.map((msg) => {
            const isMine = Boolean(user?.id && msg.user_id === user.id)
            return (
              <div
                key={msg.id}
                className={`flex flex-col ${isMine ? 'items-end' : 'items-start'}`}
              >
                <div
                  className={`max-w-[88%] px-3.5 py-2.5 shadow-sm ${
                    isMine
                      ? 'rounded-2xl rounded-br-md bg-[#0A5C40] text-white'
                      : 'rounded-2xl rounded-bl-md border border-slate-200/70 bg-white text-[#0F172A]'
                  }`}
                >
                  <div className="flex items-baseline justify-between gap-3">
                    <span
                      className={`truncate text-[11px] font-bold ${
                        isMine ? 'text-[#DFF6EC]' : 'text-[#0A5C40]'
                      }`}
                    >
                      {msg.user_name || 'Fan'}
                      {isMine && (
                        <span className="ml-1.5 inline-flex items-center rounded-full bg-white/20 px-1.5 py-0.5 text-[9px] font-extrabold tracking-wide uppercase">
                          You
                        </span>
                      )}
                    </span>
                    <span
                      className={`tabular-score shrink-0 text-[10px] font-medium ${
                        isMine ? 'text-emerald-200' : 'text-[#94A3B8]'
                      }`}
                    >
                      {formatTimestamp(msg.created_at)}
                    </span>
                  </div>
                  <p className="mt-0.5 break-words text-xs leading-relaxed sm:text-sm">
                    {msg.text}
                  </p>
                </div>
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
          className={`mx-3.5 mb-2 mt-2 rounded-2xl px-3.5 py-2.5 text-xs font-semibold ${
            errorState.kind === 'ratelimit'
              ? 'bg-amber-50 text-amber-800 ring-1 ring-amber-200'
              : 'bg-rose-50 text-rose-700 ring-1 ring-rose-200'
          }`}
        >
          {errorState.text}
          {errorState.kind === 'moderation' && (
            <span className="mt-0.5 block font-normal text-rose-600">
              Edit your message below and try again.
            </span>
          )}
        </div>
      )}

      {/* Composer */}
      <div className="border-t border-slate-100 bg-white p-3">
        {!user ? (
          <button
            type="button"
            onClick={onOpenAuth}
            className="kb-btn-primary w-full py-2.5 text-sm shadow-[0_6px_16px_rgba(10,92,64,0.28)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0A5C40]"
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
              className="min-w-0 flex-1 rounded-full border border-slate-200 bg-[#F4F7FA] px-4 py-2.5 text-sm text-[#0F172A] placeholder-[#94A3B8] transition focus:border-[#0A5C40] focus:bg-white focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
            />
            <button
              type="submit"
              aria-label={cooldownSeconds > 0 ? `Rate limited, retry in ${cooldownSeconds} seconds` : 'Send'}
              disabled={sending || cooldownSeconds > 0 || !text.trim()}
              className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#0A5C40] text-white shadow-[0_6px_14px_rgba(10,92,64,0.28)] transition hover:bg-[#064E3B] active:scale-95 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0A5C40] disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-400 disabled:shadow-none"
            >
              {cooldownSeconds > 0 ? (
                <span className="tabular-score text-xs font-bold">{cooldownSeconds}s</span>
              ) : (
                <SendIcon />
              )}
            </button>
          </form>
        )}
      </div>
    </section>
  )
}
