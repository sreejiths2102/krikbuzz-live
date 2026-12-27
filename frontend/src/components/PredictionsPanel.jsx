import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { getMyPredictions, submitPrediction } from '../api/client'

const BUCKETS = [
  { value: '0-5', label: '0–5', hint: 'Tight over' },
  { value: '6-10', label: '6–10', hint: 'Steady over' },
  { value: '11+', label: '11+', hint: 'Big over' },
]

function getNextPredictableOver(match, scorecard, balls) {
  const matchInnings = Number(match?.current_innings ?? 1)
  const scorecardInnings = Number(scorecard?.current_innings ?? matchInnings)
  const maxOvers = Number(match?.overs_per_innings ?? 20)
  let innings = Math.max(matchInnings, scorecardInnings)
  let currentOver = innings > scorecardInnings ? 1 : Number(scorecard?.current_over ?? 1)

  if (
    innings === 1 &&
    (Number(scorecard?.wickets ?? 0) >= 10 || currentOver > maxOvers)
  ) {
    innings = 2
    currentOver = 1
  }

  const currentOverStarted = balls.some(
    (ball) => Number(ball.innings) === innings && Number(ball.over) === currentOver,
  )

  const targetOver = currentOverStarted ? currentOver + 1 : currentOver
  const isAvailable = match?.status !== 'completed' && targetOver <= maxOvers

  return {
    innings,
    targetOver,
    maxOvers,
    isAvailable,
  }
}

function getRankMedalClass(index) {
  if (index === 0) return 'bg-amber-100 text-amber-800 ring-1 ring-amber-300'
  if (index === 1) return 'bg-slate-200 text-slate-700 ring-1 ring-slate-300'
  if (index === 2) return 'bg-orange-100 text-orange-800 ring-1 ring-orange-300'
  return 'bg-[#EDF2F7] text-[#64748B]'
}

function CheckCircleIcon({ className = 'h-7 w-7' }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <circle cx="12" cy="12" r="10" fill="#0A5C40" />
      <path
        d="m8 12.2 2.6 2.6 5.4-5.6"
        fill="none"
        stroke="#FFFFFF"
        strokeWidth="2.3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

function BarsIcon({ className = 'h-4 w-4' }) {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" className={className} aria-hidden="true">
      <rect x="4" y="12" width="3.5" height="8" rx="1.2" />
      <rect x="10.25" y="5" width="3.5" height="15" rx="1.2" />
      <rect x="16.5" y="9" width="3.5" height="11" rx="1.2" />
    </svg>
  )
}

function TrophyIllustration() {
  return (
    <svg
      viewBox="0 0 120 92"
      className="mx-auto h-20 w-28"
      aria-hidden="true"
    >
      <ellipse cx="60" cy="81" rx="34" ry="7" fill="#E2E8F0" />
      <path
        d="M36 22H26a8 8 0 0 0 8 14h2"
        fill="none"
        stroke="#CBD5E1"
        strokeWidth="5"
        strokeLinecap="round"
      />
      <path
        d="M84 22h10a8 8 0 0 1-8 14h-2"
        fill="none"
        stroke="#CBD5E1"
        strokeWidth="5"
        strokeLinecap="round"
      />
      <path
        d="M34 14h52v22c0 14.36-11.64 26-26 26S34 50.36 34 36V14Z"
        fill="#CBD5E1"
      />
      <path
        d="M34 14h26v48C45.64 62 34 50.36 34 36V14Z"
        fill="#DCE4EE"
      />
      <rect x="54" y="60" width="12" height="11" rx="2" fill="#94A3B8" />
      <rect x="42" y="70" width="36" height="8" rx="4" fill="#64748B" />
      <path d="m22 46 2 5 5 2-5 2-2 5-2-5-5-2 5-2 2-5Z" fill="#FACC15" />
      <circle cx="96" cy="49" r="3" fill="#34D399" />
      <circle cx="101" cy="20" r="2.2" fill="#FACC15" />
    </svg>
  )
}

export default function PredictionsPanel({
  matchId,
  match,
  scorecard,
  balls = [],
  leaderboard = [],
  user = null,
  onOpenAuth,
}) {
  const [myPredictions, setMyPredictions] = useState([])
  const [submittingBucket, setSubmittingBucket] = useState(null)
  const [feedback, setFeedback] = useState(null)
  const predictionCardRef = useRef(null)

  const { innings, targetOver, isAvailable } = useMemo(
    () => getNextPredictableOver(match, scorecard, balls),
    [match, scorecard, balls],
  )

  const selectedByOver = useMemo(() => {
    const map = {}
    for (const pred of myPredictions) {
      map[`${pred.innings}-${pred.over}`] = pred.bucket
    }
    return map
  }, [myPredictions])

  const overKey = `${innings}-${targetOver}`
  const lockedChoice = selectedByOver[overKey] ?? null

  const refreshMyPredictions = useCallback(async () => {
    if (!user?.id || !matchId) {
      setMyPredictions([])
      return
    }
    try {
      const data = await getMyPredictions(matchId)
      if (Array.isArray(data)) {
        setMyPredictions(data)
      }
    } catch {
      // Non-fatal; leaderboard and submission still work normally.
    }
  }, [matchId, user?.id])

  useEffect(() => {
    void refreshMyPredictions()
  }, [refreshMyPredictions, leaderboard])

  useEffect(() => {
    setFeedback(null)
  }, [overKey, matchId])

  useEffect(() => {
    if (!user?.id) {
      setMyPredictions([])
    }
    setFeedback(null)
  }, [user?.id, matchId])

  const handlePredict = async (bucket) => {
    if (!user) {
      onOpenAuth?.()
      return
    }
    if (lockedChoice || submittingBucket || !isAvailable) return

    setSubmittingBucket(bucket)
    setFeedback(null)

    try {
      const created = await submitPrediction(matchId, {
        innings,
        over: targetOver,
        bucket,
      })
      if (created) {
        setMyPredictions((prev) => [
          created,
          ...prev.filter((p) => !(p.innings === created.innings && p.over === created.over)),
        ])
      } else {
        void refreshMyPredictions()
      }
      setFeedback({
        kind: 'success',
        text: `Locked in ${bucket} runs for Innings ${innings}, Over ${targetOver}.`,
      })
    } catch (err) {
      if (err?.status === 401) {
        onOpenAuth?.()
      } else if (err?.status === 409) {
        void refreshMyPredictions()
      }
      setFeedback({
        kind: 'error',
        text: err?.message || 'Could not submit prediction. Please try again.',
      })
    } finally {
      setSubmittingBucket(null)
    }
  }

  const isCompleted = match?.status === 'completed'

  const handleEmptyStateCta = () => {
    if (!user) {
      onOpenAuth?.()
      return
    }
    predictionCardRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }

  return (
    <div className="space-y-4">
      {/* Prediction Card with Emerald Left Accent */}
      <section
        ref={predictionCardRef}
        aria-labelledby="prediction-card-heading"
        className="kb-card-accent p-4 sm:p-5"
      >
        <div className="flex items-start justify-between gap-2.5">
          <div className="flex min-w-0 items-start gap-3">
            {isCompleted && <CheckCircleIcon className="mt-0.5 h-7 w-7 shrink-0" />}
            <div className="min-w-0">
              <h2 id="prediction-card-heading" className="text-base font-extrabold text-[#0F172A]">
                {isCompleted
                  ? 'Match Completed'
                  : isAvailable
                    ? `Predict Over ${targetOver} Runs`
                    : 'Over Predictions'}
              </h2>
              <p className="mt-0.5 text-xs font-medium text-[#64748B]">
                {isCompleted
                  ? match?.result_summary || 'Final result confirmed'
                  : `Innings ${innings} · Locks when ball 1 of Over ${targetOver} is bowled`}
              </p>
            </div>
          </div>

          {!isCompleted ? (
            <span className="shrink-0 rounded-full bg-[#DFF6EC] px-2.5 py-1 text-[10px] font-bold text-[#065F46]">
              10 pts · 3 pts
            </span>
          ) : (
            <span
              aria-hidden="true"
              className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#EDF2F7] text-sm font-bold text-[#0F172A]"
            >
              ›
            </span>
          )}
        </div>

        {isCompleted ? (
          <div
            role="status"
            className="kb-pill-mint mt-4 flex items-center justify-center gap-2 px-4 py-3 text-center text-xs sm:text-sm"
          >
            <BarsIcon className="h-4 w-4 text-[#0A5C40]" />
            <span>Match Completed — Predictions Locked</span>
          </div>
        ) : !isAvailable ? (
          <p className="mt-4 rounded-2xl bg-[#EDF2F7] px-4 py-5 text-center text-xs font-medium text-[#64748B]">
            No upcoming over available to predict right now.
          </p>
        ) : !user ? (
          <div className="mt-4 rounded-2xl bg-[#F1F5F9] p-5 text-center">
            <p className="text-xs font-medium text-[#334155]">
              Sign in to lock your prediction for Over {targetOver} and climb the leaderboard.
            </p>
            <button
              type="button"
              onClick={onOpenAuth}
              className="kb-btn-primary mt-3.5 px-5 py-2.5 text-xs shadow-[0_6px_16px_rgba(10,92,64,0.28)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0A5C40]"
            >
              Login to Predict
            </button>
          </div>
        ) : (
          <div
            className="mt-4 grid grid-cols-3 gap-2.5"
            role="group"
            aria-label={`Run buckets for over ${targetOver}`}
          >
            {BUCKETS.map((option) => {
              const isSelected = lockedChoice === option.value
              const isSubmitting = submittingBucket === option.value
              const isDisabled = Boolean(lockedChoice) || Boolean(submittingBucket)

              return (
                <button
                  key={option.value}
                  type="button"
                  disabled={isDisabled}
                  aria-pressed={isSelected}
                  onClick={() => handlePredict(option.value)}
                  className={`relative flex flex-col items-center justify-center rounded-2xl px-2 py-4 text-center transition duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0A5C40] ${
                    isSelected
                      ? 'bg-[#0A5C40] text-white shadow-[0_8px_20px_rgba(10,92,64,0.3)]'
                      : isDisabled
                        ? 'cursor-not-allowed bg-slate-100 text-slate-400'
                        : 'border border-emerald-100 bg-[#F4FBF8] text-[#0F172A] hover:border-[#0A5C40]/40 hover:bg-[#DFF6EC] active:scale-95'
                  }`}
                >
                  {isSelected && (
                    <span
                      aria-hidden="true"
                      className="absolute right-2 top-2 inline-flex h-4 w-4 items-center justify-center rounded-full bg-white text-[10px] font-extrabold text-[#0A5C40]"
                    >
                      ✓
                    </span>
                  )}
                  <span className="tabular-score text-lg font-extrabold">
                    {option.label}
                  </span>
                  <span
                    className={`mt-0.5 text-[11px] font-semibold ${
                      isSelected ? 'text-[#DFF6EC]' : 'text-[#64748B]'
                    }`}
                  >
                    {isSubmitting ? 'Saving...' : isSelected ? 'Locked' : option.hint}
                  </span>
                </button>
              )
            })}
          </div>
        )}

        {feedback && (
          <p
            role={feedback.kind === 'error' ? 'alert' : 'status'}
            className={`mt-3 rounded-2xl px-3.5 py-2.5 text-xs font-semibold ${
              feedback.kind === 'error'
                ? 'bg-rose-50 text-rose-700'
                : 'bg-[#DFF6EC] text-[#065F46]'
            }`}
          >
            {feedback.text}
          </p>
        )}

        {user && myPredictions.length > 0 && (
          <div className="mt-4 border-t border-slate-100 pt-3.5">
            <h3 className="mb-2 text-[11px] font-extrabold tracking-wider text-[#64748B] uppercase">
              Your Predictions
            </h3>
            <ul className="space-y-1.5">
              {myPredictions.slice(0, 6).map((pred) => {
                const isScored = pred.points !== null && pred.points !== undefined
                return (
                  <li
                    key={`${pred.innings}-${pred.over}`}
                    className="flex items-center justify-between gap-2 rounded-2xl bg-[#F4F7FA] px-3 py-2 text-xs"
                  >
                    <span className="font-semibold text-[#0F172A]">
                      Inn {pred.innings} · Over {pred.over}{' '}
                      <span className="ml-1 font-bold text-[#0A5C40]">{pred.bucket}</span>
                    </span>
                    {isScored ? (
                      <span
                        className={`tabular-score rounded-full px-2.5 py-0.5 text-[11px] font-extrabold ${
                          pred.points === 10
                            ? 'bg-[#0A5C40] text-white'
                            : pred.points === 3
                              ? 'bg-[#DFF6EC] text-[#065F46]'
                              : 'bg-slate-200 text-slate-700'
                        }`}
                      >
                        +{pred.points} pts
                      </span>
                    ) : (
                      <span className="rounded-full bg-amber-50 px-2.5 py-0.5 text-[11px] font-bold text-amber-800 ring-1 ring-amber-200">
                        Pending
                      </span>
                    )}
                  </li>
                )
              })}
            </ul>
          </div>
        )}
      </section>

      {/* Live Leaderboard Card */}
      <section aria-labelledby="leaderboard-heading" className="kb-card p-4 sm:p-5">
        <div className="flex items-center justify-between gap-2">
          <h2 id="leaderboard-heading" className="text-base font-extrabold text-[#0F172A]">
            Live Leaderboard
          </h2>
          <span className="rounded-full bg-[#EDF2F7] px-3 py-1 text-[11px] font-semibold text-[#475569]">
            Updates per over
          </span>
        </div>

        {leaderboard.length === 0 ? (
          <div role="status" className="px-3 pb-2 pt-5 text-center">
            <TrophyIllustration />
            <p className="mx-auto mt-2 max-w-[260px] text-xs font-medium leading-relaxed text-[#64748B] sm:text-sm">
              No points scored yet — make a prediction before the next over!
            </p>
            {!isCompleted && isAvailable && (
              <button
                type="button"
                onClick={handleEmptyStateCta}
                className="kb-btn-primary mt-4 inline-flex items-center px-5 py-2.5 text-xs shadow-[0_6px_16px_rgba(10,92,64,0.28)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0A5C40] sm:text-sm"
              >
                {user ? 'Make a Prediction' : 'Login to Predict'}
              </button>
            )}
          </div>
        ) : (
          <div className="mt-3 overflow-hidden">
            <table className="w-full text-left text-xs sm:text-sm">
              <thead className="text-[10px] font-bold tracking-wider text-[#64748B] uppercase">
                <tr>
                  <th scope="col" className="w-14 pb-2 pl-2">Rank</th>
                  <th scope="col" className="pb-2">Fan</th>
                  <th scope="col" className="w-20 pb-2 pr-2 text-right">Pts</th>
                </tr>
              </thead>
              <tbody>
                {leaderboard.map((entry, idx) => {
                  const isCurrentUser = Boolean(user?.id && entry.user_id === user.id)
                  return (
                    <tr
                      key={entry.user_id}
                      className={
                        isCurrentUser
                          ? 'bg-[#DFF6EC] text-[#0F172A]'
                          : 'bg-white text-[#0F172A]'
                      }
                    >
                      <td
                        className={`py-2.5 pl-2 ${
                          isCurrentUser ? 'rounded-l-2xl' : 'border-t border-slate-100'
                        }`}
                      >
                        <span
                          className={`tabular-score inline-flex h-7 w-7 items-center justify-center rounded-full text-xs font-extrabold ${getRankMedalClass(idx)}`}
                        >
                          {idx + 1}
                        </span>
                      </td>
                      <td
                        className={`py-2.5 font-semibold ${
                          isCurrentUser ? '' : 'border-t border-slate-100'
                        }`}
                      >
                        <span className="break-words">{entry.name}</span>
                        {isCurrentUser && (
                          <span className="ml-2 rounded-full bg-[#0A5C40] px-2 py-0.5 text-[10px] font-bold text-white uppercase">
                            You
                          </span>
                        )}
                      </td>
                      <td
                        className={`tabular-score py-2.5 pr-2 text-right font-extrabold text-[#0A5C40] ${
                          isCurrentUser ? 'rounded-r-2xl' : 'border-t border-slate-100'
                        }`}
                      >
                        {entry.points}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
