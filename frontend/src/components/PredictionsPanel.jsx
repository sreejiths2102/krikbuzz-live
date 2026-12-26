import { useEffect, useMemo, useState } from 'react'
import { submitPrediction } from '../api/client'

const BUCKETS = [
  { value: '0-5', label: '0–5', hint: 'Tight over' },
  { value: '6-10', label: '6–10', hint: 'Steady over' },
  { value: '11+', label: '11+', hint: 'Big over' },
]

function getNextPredictableOver(match, scorecard, balls) {
  const innings = Number(scorecard?.current_innings ?? match?.current_innings ?? 1)
  const currentOver = Number(scorecard?.current_over ?? 1)
  const maxOvers = Number(match?.overs_per_innings ?? 20)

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

export default function PredictionsPanel({
  matchId,
  match,
  scorecard,
  balls = [],
  leaderboard = [],
  user = null,
  onOpenAuth,
}) {
  const [selectedByOver, setSelectedByOver] = useState({})
  const [submittingBucket, setSubmittingBucket] = useState(null)
  const [feedback, setFeedback] = useState(null)

  const { innings, targetOver, isAvailable } = useMemo(
    () => getNextPredictableOver(match, scorecard, balls),
    [match, scorecard, balls],
  )

  const overKey = `${innings}-${targetOver}`
  const lockedChoice = selectedByOver[overKey] ?? null

  useEffect(() => {
    setFeedback(null)
  }, [overKey, matchId])

  useEffect(() => {
    setSelectedByOver({})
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
      await submitPrediction(matchId, {
        innings,
        over: targetOver,
        bucket,
      })
      setSelectedByOver((prev) => ({ ...prev, [overKey]: bucket }))
      setFeedback({
        kind: 'success',
        text: `Locked in ${bucket} runs for Innings ${innings}, Over ${targetOver}.`,
      })
    } catch (err) {
      if (err?.status === 401) {
        onOpenAuth?.()
      }
      setFeedback({
        kind: 'error',
        text: err?.message || 'Could not submit prediction. Please try again.',
      })
    } finally {
      setSubmittingBucket(null)
    }
  }

  return (
    <div className="space-y-4">
      {/* Prediction Card */}
      <section
        aria-labelledby="prediction-card-heading"
        className="rounded-2xl border border-slate-800 bg-slate-900/90 p-4 shadow-lg shadow-black/20"
      >
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 id="prediction-card-heading" className="text-base font-bold text-white">
              {isAvailable ? `Predict Over ${targetOver} Runs` : 'Over Predictions'}
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Innings {innings} • Locks as soon as the first ball of Over {targetOver} is bowled
            </p>
          </div>
          <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-300">
            10 pts exact · 3 pts adjacent
          </span>
        </div>

        {!isAvailable ? (
          <p className="mt-4 rounded-xl border border-slate-800 bg-slate-950/60 px-3 py-4 text-center text-xs text-slate-400">
            No upcoming over available to predict right now.
          </p>
        ) : !user ? (
          <div className="mt-4 rounded-xl border border-slate-800 bg-slate-950/70 p-4 text-center">
            <p className="text-xs text-slate-300">
              Sign in to lock your prediction for Over {targetOver} and climb the leaderboard.
            </p>
            <button
              type="button"
              onClick={onOpenAuth}
              className="mt-3 rounded-lg bg-emerald-500 px-4 py-2 text-xs font-bold text-slate-950 transition hover:bg-emerald-400 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-400"
            >
              Login to Predict
            </button>
          </div>
        ) : (
          <div className="mt-4 grid grid-cols-3 gap-2.5" role="group" aria-label={`Run buckets for over ${targetOver}`}>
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
                  className={`flex flex-col items-center justify-center rounded-xl border px-2 py-3.5 text-center transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-400 ${
                    isSelected
                      ? 'border-emerald-400 bg-emerald-500/20 text-emerald-200 ring-1 ring-emerald-400/50'
                      : isDisabled
                        ? 'cursor-not-allowed border-slate-800 bg-slate-950/50 text-slate-500'
                        : 'border-slate-700 bg-slate-950 text-slate-100 hover:border-emerald-500/70 hover:bg-emerald-500/10'
                  }`}
                >
                  <span className="font-mono text-lg font-extrabold tabular-nums">
                    {option.label}
                  </span>
                  <span className="mt-0.5 text-[11px] font-medium opacity-80">
                    {isSubmitting ? 'Saving...' : isSelected ? 'Locked ✓' : option.hint}
                  </span>
                </button>
              )
            })}
          </div>
        )}

        {feedback && (
          <p
            role={feedback.kind === 'error' ? 'alert' : 'status'}
            className={`mt-3 rounded-lg border px-3 py-2 text-xs font-medium ${
              feedback.kind === 'error'
                ? 'border-rose-500/40 bg-rose-500/15 text-rose-200'
                : 'border-emerald-500/40 bg-emerald-500/15 text-emerald-200'
            }`}
          >
            {feedback.text}
          </p>
        )}
      </section>

      {/* Live Leaderboard Card */}
      <section
        aria-labelledby="leaderboard-heading"
        className="rounded-2xl border border-slate-800 bg-slate-900/90 p-4 shadow-lg shadow-black/20"
      >
        <div className="flex items-center justify-between gap-2">
          <h2 id="leaderboard-heading" className="text-base font-bold text-white">
            Live Leaderboard
          </h2>
          <span className="text-[11px] font-medium text-slate-400">
            Updates after each over
          </span>
        </div>

        {leaderboard.length === 0 ? (
          <p
            role="status"
            className="mt-3 rounded-xl border border-dashed border-slate-700 bg-slate-950/60 px-4 py-6 text-center text-xs text-slate-400"
          >
            No points scored yet — make a prediction before the next over!
          </p>
        ) : (
          <div className="mt-3 overflow-hidden rounded-xl border border-slate-800">
            <table className="w-full text-left text-xs sm:text-sm">
              <thead className="bg-slate-950/90 text-[11px] tracking-wider text-slate-400 uppercase">
                <tr>
                  <th scope="col" className="w-14 px-3 py-2">Rank</th>
                  <th scope="col" className="px-3 py-2">Fan</th>
                  <th scope="col" className="w-20 px-3 py-2 text-right">Pts</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {leaderboard.map((entry, idx) => {
                  const isCurrentUser = Boolean(user?.id && entry.user_id === user.id)
                  return (
                    <tr
                      key={entry.user_id}
                      className={
                        isCurrentUser
                          ? 'bg-emerald-500/15 text-emerald-100'
                          : 'bg-slate-900/60 text-slate-200'
                      }
                    >
                      <td className="px-3 py-2.5 font-mono font-bold tabular-nums text-slate-400">
                        #{idx + 1}
                      </td>
                      <td className="px-3 py-2.5 font-medium">
                        <span className="break-words">{entry.name}</span>
                        {isCurrentUser && (
                          <span className="ml-2 rounded bg-emerald-500/30 px-1.5 py-0.5 text-[10px] font-bold text-emerald-200 uppercase">
                            You
                          </span>
                        )}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono font-extrabold tabular-nums text-emerald-300">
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
