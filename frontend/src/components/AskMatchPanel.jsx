import { useCallback, useEffect, useRef, useState } from 'react'
import { askMatch } from '../api/client'

const STARTER_QUESTIONS = [
  'Who is the top scorer?',
  'Who has the best bowling figures?',
  'How many runs were scored in the last over?',
]

function getSpeechRecognitionCtor() {
  if (typeof window === 'undefined') return null
  return window.SpeechRecognition || window.webkitSpeechRecognition || null
}

function isSpeechSynthesisSupported() {
  return typeof window !== 'undefined' && 'speechSynthesis' in window
}

function MicIcon({ className = 'h-4 w-4' }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.1"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
      <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
      <line x1="12" y1="19" x2="12" y2="22" />
    </svg>
  )
}

function SpeakerIcon({ className = 'h-3.5 w-3.5' }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.1"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
      <path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
      <path d="M19.07 4.93a10 10 0 0 1 0 14.14" />
    </svg>
  )
}

function ArrowUpIcon({ className = 'h-4 w-4' }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.4"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      <path d="M12 19V5" />
      <path d="m5 12 7-7 7 7" />
    </svg>
  )
}

export default function AskMatchPanel({ matchId }) {
  const [question, setQuestion] = useState('')
  const [history, setHistory] = useState([])
  const [loading, setLoading] = useState(false)
  const [isListening, setIsListening] = useState(false)
  const [voiceError, setVoiceError] = useState('')
  const [readAloud, setReadAloud] = useState(false)

  const recognitionSupported = Boolean(getSpeechRecognitionCtor())
  const ttsSupported = isSpeechSynthesisSupported()

  const recognitionRef = useRef(null)
  const finalTranscriptRef = useRef('')
  const manualAbortRef = useRef(false)
  const readAloudRef = useRef(readAloud)
  const submitQuestionRef = useRef(null)

  useEffect(() => {
    readAloudRef.current = readAloud
    if (!readAloud && ttsSupported) {
      window.speechSynthesis.cancel()
    }
  }, [readAloud, ttsSupported])

  const speakAnswer = useCallback(
    (text) => {
      if (!ttsSupported || !readAloudRef.current || !text) return
      try {
        window.speechSynthesis.cancel()
        const utterance = new SpeechSynthesisUtterance(text)
        utterance.rate = 1.02
        window.speechSynthesis.speak(utterance)
      } catch {
        // Ignore speech synthesis errors cleanly.
      }
    },
    [ttsSupported],
  )

  const submitQuestion = useCallback(
    async (rawQuestion) => {
      const cleaned = rawQuestion.trim()
      if (!cleaned || loading) return

      const entryId = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`
      setLoading(true)
      setQuestion('')
      setVoiceError('')

      setHistory((prev) => [
        ...prev,
        { id: entryId, question: cleaned, answer: null, error: null },
      ])

      try {
        const data = await askMatch(matchId, cleaned)
        const answerText = data?.answer || 'No answer returned.'
        setHistory((prev) =>
          prev.map((item) =>
            item.id === entryId ? { ...item, answer: answerText } : item,
          ),
        )
        speakAnswer(answerText)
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
    },
    [matchId, loading, speakAnswer],
  )

  useEffect(() => {
    submitQuestionRef.current = submitQuestion
  }, [submitQuestion])

  useEffect(() => {
    return () => {
      manualAbortRef.current = true
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort()
        } catch {
          // Ignore teardown errors.
        }
        recognitionRef.current = null
      }
      if (ttsSupported) {
        window.speechSynthesis.cancel()
      }
    }
  }, [ttsSupported])

  const handleToggleVoice = () => {
    const SpeechRecognitionCtor = getSpeechRecognitionCtor()
    if (!SpeechRecognitionCtor) return

    if (isListening && recognitionRef.current) {
      manualAbortRef.current = true
      try {
        recognitionRef.current.stop()
      } catch {
        // Ignore stop errors.
      }
      setIsListening(false)
      return
    }

    setVoiceError('')
    finalTranscriptRef.current = ''
    manualAbortRef.current = false

    const recognition = new SpeechRecognitionCtor()
    recognition.lang = (typeof navigator !== 'undefined' && navigator.language) || 'en-IN'
    recognition.interimResults = true
    recognition.maxAlternatives = 1
    recognition.continuous = false

    recognition.onstart = () => {
      setIsListening(true)
    }

    recognition.onresult = (event) => {
      let interim = ''
      let finalized = ''
      for (let i = 0; i < event.results.length; i += 1) {
        const result = event.results[i]
        const text = result[0]?.transcript || ''
        if (result.isFinal) {
          finalized += text
        } else {
          interim += text
        }
      }
      const combined = `${finalized}${interim}`.trim()
      setQuestion(combined)
      if (finalized.trim()) {
        finalTranscriptRef.current = finalized.trim()
      }
    }

    recognition.onerror = (event) => {
      const code = event?.error
      if (code === 'aborted') return
      if (code === 'not-allowed' || code === 'service-not-allowed') {
        setVoiceError(
          'Microphone permission denied. Allow mic access in your browser settings or type your question.',
        )
      } else if (code === 'no-speech') {
        setVoiceError("Didn't catch any speech. Tap the mic and try again.")
      } else {
        setVoiceError('Voice input hit an issue. Please try again or type your question.')
      }
    }

    recognition.onend = () => {
      setIsListening(false)
      recognitionRef.current = null
      const transcript = finalTranscriptRef.current.trim()
      finalTranscriptRef.current = ''
      if (transcript && !manualAbortRef.current) {
        void submitQuestionRef.current?.(transcript)
      }
    }

    recognitionRef.current = recognition
    try {
      recognition.start()
    } catch {
      recognitionRef.current = null
      setIsListening(false)
      setVoiceError('Could not start voice recognition. Please try again.')
    }
  }

  const handleSubmit = (event) => {
    event.preventDefault()
    void submitQuestion(question)
  }

  return (
    <section
      aria-labelledby="ask-match-heading"
      className="kb-card flex flex-col p-5"
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 id="ask-match-heading" className="text-base font-extrabold text-[#0F172A]">
            Ask the Match
          </h2>
          <p className="mt-0.5 text-xs text-[#64748B]">
            Grounded strictly in live stored match stats — zero guesswork.
          </p>
        </div>

        {ttsSupported && (
          <button
            type="button"
            aria-pressed={readAloud}
            onClick={() => setReadAloud((prev) => !prev)}
            className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1.5 text-[11px] font-bold transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0A5C40] ${
              readAloud
                ? 'bg-[#0A5C40] text-white shadow-sm'
                : 'bg-[#DFF6EC] text-[#065F46] hover:bg-emerald-100'
            }`}
          >
            <SpeakerIcon />
            <span>Read aloud</span>
          </button>
        )}
      </div>

      {/* Starter chips */}
      <div className="mt-3.5 flex flex-wrap gap-2" role="group" aria-label="Starter questions">
        {STARTER_QUESTIONS.map((prompt) => (
          <button
            key={prompt}
            type="button"
            disabled={loading}
            onClick={() => submitQuestion(prompt)}
            className="kb-pill-mint px-3.5 py-1.5 text-left text-xs transition hover:bg-emerald-200/70 active:scale-[0.98] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0A5C40] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {prompt}
          </button>
        ))}
      </div>

      {/* Conversation list */}
      <div className="mt-4 space-y-3" aria-live="polite">
        {history.length === 0 ? (
          <p className="rounded-2xl bg-[#F1F5F9] px-4 py-6 text-center text-xs font-medium text-[#64748B]">
            Tap a starter question above{recognitionSupported ? ', use the mic,' : ''} or ask anything about runs, wickets, batters, or bowlers.
          </p>
        ) : (
          history.map((item) => (
            <div key={item.id} className="space-y-1.5">
              {/* User question speech bubble */}
              <div className="flex justify-end">
                <p className="max-w-[85%] rounded-2xl rounded-br-md bg-[#0A5C40] px-3.5 py-2 text-xs font-semibold text-white shadow-sm sm:text-sm">
                  {item.question}
                </p>
              </div>

              {/* AI grounded answer speech bubble */}
              <div className="flex justify-start">
                {item.answer !== null ? (
                  <p className="max-w-[90%] rounded-2xl rounded-bl-md bg-[#F1F5F9] px-3.5 py-2.5 text-xs leading-relaxed text-[#0F172A] sm:text-sm">
                    {item.answer}
                  </p>
                ) : item.error ? (
                  <p
                    role="alert"
                    className="max-w-[90%] rounded-2xl rounded-bl-md bg-rose-50 px-3.5 py-2.5 text-xs font-semibold text-rose-700"
                  >
                    {item.error}
                  </p>
                ) : (
                  <div className="flex items-center gap-2 rounded-2xl rounded-bl-md bg-[#F1F5F9] px-3.5 py-2.5 text-xs font-medium text-[#64748B]">
                    <span
                      className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-emerald-200 border-t-[#0A5C40]"
                      aria-hidden="true"
                    />
                    Checking live match stats...
                  </div>
                )}
              </div>
            </div>
          ))
        )}
      </div>

      {/* Voice listening status / gentle error banner */}
      {isListening && (
        <p
          role="status"
          aria-live="polite"
          className="mt-3 flex items-center gap-2 rounded-2xl bg-rose-50 px-3.5 py-2 text-xs font-semibold text-rose-700 ring-1 ring-rose-200"
        >
          <span className="h-2 w-2 animate-pulse rounded-full bg-rose-500" aria-hidden="true" />
          Listening... speak your question
        </p>
      )}

      {voiceError && (
        <p
          role="alert"
          className="mt-3 rounded-2xl bg-amber-50 px-3.5 py-2 text-xs font-medium text-amber-800 ring-1 ring-amber-200"
        >
          {voiceError}
        </p>
      )}

      {/* Pill question form with circular mic & send buttons */}
      <form onSubmit={handleSubmit} className="mt-3.5 flex items-center gap-2">
        <label htmlFor="ask-match-input" className="sr-only">
          Ask a question about this match
        </label>
        <input
          id="ask-match-input"
          type="text"
          value={question}
          onChange={(e) => {
            setQuestion(e.target.value)
            if (voiceError) setVoiceError('')
          }}
          placeholder={isListening ? 'Listening...' : 'Ask about this match...'}
          className="min-w-0 flex-1 rounded-full border border-slate-200 bg-[#F4F7FA] px-4 py-2.5 text-sm text-[#0F172A] placeholder-[#94A3B8] transition focus:border-[#0A5C40] focus:bg-white focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
        />

        {recognitionSupported && (
          <button
            type="button"
            aria-label="Ask by voice"
            aria-pressed={isListening}
            disabled={loading && !isListening}
            onClick={handleToggleVoice}
            className={`inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0A5C40] disabled:cursor-not-allowed disabled:opacity-50 ${
              isListening
                ? 'animate-pulse bg-rose-500 text-white shadow-md shadow-rose-500/35'
                : 'bg-[#DFF6EC] text-[#0A5C40] hover:bg-emerald-200/70 active:scale-95'
            }`}
          >
            <MicIcon />
          </button>
        )}

        <button
          type="submit"
          aria-label={loading ? 'Asking' : 'Ask'}
          disabled={loading || !question.trim()}
          className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#0A5C40] text-white shadow-[0_6px_14px_rgba(10,92,64,0.28)] transition hover:bg-[#064E3B] active:scale-95 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0A5C40] disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-400 disabled:shadow-none"
        >
          <ArrowUpIcon />
        </button>
      </form>
    </section>
  )
}
