import { useState } from 'react'
import { askMatch } from '../api/client'

const STARTER_QUESTIONS = [
  'Who is the top scorer?',
  'Who has the best bowling figures?',
  'How many runs were scored in the last over?',
]

export default function AskMatchPanel({ matchId }) {
  const [question, setQuestion] = useState('')
  const [history, setHistory] = useState([])
  const [loading, setLoading] = useState(false)

  const submitQuestion = async (rawQuestion) => {
    const cleaned = rawQuestion.trim()
    if (!cleaned || loading) return

    const entryId = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`
    setLoading(true)
    setQuestion('')

    setHistory((prev) => [
      ...prev,
      { id: entryId, question: cleaned, answer: null, error: null },
    ])

    try {
      const data = await askMatch(matchId, cleaned)
      setHistory((prev) =>
        prev.map((item) =>
          item.id === entryId
            ? { ...item, answer: data?.answer || 'No answer returned.' }
            : item,
        ),
      )
    } catch (err) {
      setHistory((prev) =>
        prev.map((item) =>
          item.id === entryId
            ? {
                ...item,
                error: err?.message || 'Unable to answer right now. Please try again.',
              }
            : item,
        ),
      )
    } finally {
      setLoading(false)
    }
  }

  const handleSubmit = (event) => {
    event.preventDefault()
    void submitQuestion(question)
  }

  return (
    <section
      aria-labelledby="ask-match-heading"
      className="flex flex-col rounded-2xl border border-slate-800 bg-slate-900/90 p-4 shadow-lg shadow-black/20"
    >
      <div>
        <h2 id="ask-match-heading" className="text-base font-bold text-white">
          Ask the Match
        </h2>
        <p className="mt-0.5 text-xs text-slate-400">
          Answers are grounded strictly in live stored match stats — no guessing or made-up numbers.
        </p>
      </div>

      {/* Starter chips */}
      <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label="Starter questions">
        {STARTER_QUESTIONS.map((prompt) => (
          <button
            key={prompt}
            type="button"
            disabled={loading}
            onClick={() => submitQuestion(prompt)}
            className="rounded-full border border-slate-700 bg-slate-950 px-3 py-1.5 text-left text-xs font-medium text-slate-200 transition hover:border-emerald-500/60 hover:bg-emerald-500/10 hover:text-emerald-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {prompt}
          </button>
        ))}
      </div>

      {/* Conversation list */}
      <div className="mt-4 space-y-3" aria-live="polite">
        {history.length === 0 ? (
          <p className="rounded-xl border border-dashed border-slate-700 bg-slate-950/50 px-4 py-6 text-center text-xs text-slate-400">
            Tap a starter question above or ask anything about runs, wickets, batters, or bowlers.
          </p>
        ) : (
          history.map((item) => (
            <article
              key={item.id}
              className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/80 p-3"
            >
              <p className="text-xs font-semibold text-emerald-300">
                Q: <span className="text-slate-100">{item.question}</span>
              </p>

              {item.answer !== null ? (
                <p className="text-xs leading-relaxed text-slate-200 sm:text-sm">
                  {item.answer}
                </p>
              ) : item.error ? (
                <p role="alert" className="text-xs text-rose-300">
                  {item.error}
                </p>
              ) : (
                <div className="flex items-center gap-2 text-xs text-slate-400">
                  <span
                    className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-slate-600 border-t-emerald-400"
                    aria-hidden="true"
                  />
                  Checking live match stats...
                </div>
              )}
            </article>
          ))
        )}
      </div>

      {/* Question form */}
      <form onSubmit={handleSubmit} className="mt-4 flex items-center gap-2">
        <label htmlFor="ask-match-input" className="sr-only">
          Ask a question about this match
        </label>
        <input
          id="ask-match-input"
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about this match..."
          className="min-w-0 flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
        />
        <button
          type="submit"
          disabled={loading || !question.trim()}
          className="shrink-0 rounded-xl bg-emerald-500 px-4 py-2.5 text-sm font-bold text-slate-950 transition hover:bg-emerald-400 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {loading ? 'Asking...' : 'Ask'}
        </button>
      </form>
    </section>
  )
}
