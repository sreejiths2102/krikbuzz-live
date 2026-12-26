function getOutcomeMeta(ball) {
  const extra = (ball.extra_type || '').toLowerCase()
  const runsBat = Number(ball.runs_bat ?? 0)
  const extras = Number(ball.extras ?? 0)
  const totalRuns = runsBat + extras

  if (ball.is_wicket) {
    const kind = ball.wicket_kind ? ball.wicket_kind.replace(/_/g, ' ') : 'out'
    return {
      badge: 'W',
      label: `WICKET (${kind})`,
      badgeClass: 'bg-rose-600 text-white border-rose-400',
      cardAccent: 'border-l-rose-500 bg-rose-950/20',
      labelClass: 'text-rose-300',
    }
  }

  if (extra === 'wide') {
    return {
      badge: extras > 1 ? `${extras}WD` : 'WD',
      label: `Wide (+${extras})`,
      badgeClass: 'bg-amber-500/20 text-amber-300 border-amber-500/50',
      cardAccent: 'border-l-amber-500 bg-slate-900/90',
      labelClass: 'text-amber-300',
    }
  }

  if (extra === 'noball' || extra === 'no_ball') {
    return {
      badge: runsBat > 0 ? `${runsBat}NB` : 'NB',
      label: `No-ball (+${totalRuns})`,
      badgeClass: 'bg-amber-500/20 text-amber-300 border-amber-500/50',
      cardAccent: 'border-l-amber-500 bg-slate-900/90',
      labelClass: 'text-amber-300',
    }
  }

  if (extra === 'bye' || extra === 'legbye' || extra === 'leg_bye') {
    const tag = extra === 'bye' ? 'B' : 'LB'
    return {
      badge: `${extras}${tag}`,
      label: `${extra === 'bye' ? 'Bye' : 'Leg bye'} (+${extras})`,
      badgeClass: 'bg-amber-500/15 text-amber-200 border-amber-500/40',
      cardAccent: 'border-l-amber-400/70 bg-slate-900/90',
      labelClass: 'text-amber-200',
    }
  }

  if (runsBat === 6) {
    return {
      badge: '6',
      label: 'SIX!',
      badgeClass: 'bg-emerald-500 text-slate-950 border-emerald-300',
      cardAccent: 'border-l-emerald-400 bg-emerald-950/20',
      labelClass: 'text-emerald-300',
    }
  }

  if (runsBat === 4) {
    return {
      badge: '4',
      label: 'FOUR!',
      badgeClass: 'bg-sky-500 text-slate-950 border-sky-300',
      cardAccent: 'border-l-sky-400 bg-sky-950/20',
      labelClass: 'text-sky-300',
    }
  }

  if (totalRuns === 0) {
    return {
      badge: '•',
      label: 'Dot ball',
      badgeClass: 'bg-slate-800 text-slate-400 border-slate-700',
      cardAccent: 'border-l-slate-700 bg-slate-900/80',
      labelClass: 'text-slate-400',
    }
  }

  return {
    badge: String(totalRuns),
    label: `${totalRuns} run${totalRuns === 1 ? '' : 's'}`,
    badgeClass: 'bg-slate-800 text-slate-100 border-slate-600',
    cardAccent: 'border-l-slate-500 bg-slate-900/90',
    labelClass: 'text-slate-300',
  }
}

export default function BallFeed({ balls = [], loading = false }) {
  if (loading) {
    return (
      <div className="space-y-2.5" aria-busy="true" aria-label="Loading ball-by-ball feed">
        {[0, 1, 2, 3].map((idx) => (
          <div
            key={idx}
            className="animate-pulse rounded-xl border border-slate-800 bg-slate-900/80 p-3.5"
          >
            <div className="flex items-start gap-3">
              <div className="h-9 w-12 shrink-0 rounded-lg bg-slate-800" />
              <div className="min-w-0 flex-1 space-y-2">
                <div className="h-3.5 w-2/3 rounded bg-slate-800" />
                <div className="h-3 w-full rounded bg-slate-800/70" />
              </div>
            </div>
          </div>
        ))}
      </div>
    )
  }

  if (!balls.length) {
    return (
      <div
        role="status"
        className="rounded-2xl border border-dashed border-slate-700 bg-slate-900/60 px-4 py-10 text-center"
      >
        <p className="text-sm font-medium text-slate-200">
          Waiting for the first delivery...
        </p>
        <p className="mt-1 text-xs text-slate-400">
          Live balls and AI commentary will appear here as soon as the bowler runs in.
        </p>
      </div>
    )
  }

  const orderedBalls = [...balls].sort((a, b) => Number(b.seq) - Number(a.seq))

  return (
    <ul aria-label="Ball-by-ball commentary feed" className="space-y-2.5">
      {orderedBalls.map((ball) => {
        const meta = getOutcomeMeta(ball)
        const displayOver = Math.max(0, Number(ball.over ?? 1) - 1)
        const overLabel = `${displayOver}.${ball.ball_in_over ?? 1}`
        const hasCommentary = typeof ball.commentary === 'string' && ball.commentary.trim().length > 0

        return (
          <li
            key={ball.seq}
            className={`rounded-xl border border-slate-800/90 border-l-4 p-3 transition ${meta.cardAccent}`}
          >
            <div className="flex items-start gap-3">
              {/* Over.ball & outcome badges */}
              <div className="flex w-12 shrink-0 flex-col items-center gap-1.5">
                <span className="rounded bg-slate-950/80 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-slate-300 tabular-nums">
                  {overLabel}
                </span>
                <span
                  aria-label={meta.label}
                  className={`inline-flex h-7 min-w-7 items-center justify-center rounded-full border px-1.5 font-mono text-[11px] font-extrabold tabular-nums ${meta.badgeClass}`}
                >
                  {meta.badge}
                </span>
              </div>

              {/* Delivery details & AI commentary */}
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5">
                  <p className="text-xs font-semibold text-slate-100 sm:text-sm">
                    {ball.bowler}{' '}
                    <span className="font-normal text-slate-400">to</span>{' '}
                    {ball.batter}
                  </p>
                  <span className={`text-[11px] font-bold ${meta.labelClass}`}>
                    {meta.label}
                  </span>
                </div>

                {hasCommentary ? (
                  <p className="mt-1.5 text-xs leading-relaxed text-slate-300 sm:text-sm">
                    {ball.commentary}
                  </p>
                ) : (
                  <p className="mt-1.5 text-xs italic text-slate-500">
                    AI commentary incoming...
                  </p>
                )}
              </div>
            </div>
          </li>
        )
      })}
    </ul>
  )
}
