function formatBallChip(ball) {
  if (!ball) {
    return { label: '·', title: 'No ball', className: 'bg-slate-800/80 text-slate-500 border-slate-700' }
  }

  const extra = (ball.extra_type || '').toLowerCase()
  const runsBat = Number(ball.runs_bat ?? 0)
  const extras = Number(ball.extras ?? 0)

  if (ball.is_wicket) {
    return {
      label: 'W',
      title: `Wicket (${ball.wicket_kind || 'out'})`,
      className: 'bg-rose-600 text-white border-rose-400 shadow-sm shadow-rose-900/50',
    }
  }
  if (extra === 'wide') {
    const label = extras > 1 ? `${extras}wd` : 'wd'
    return {
      label,
      title: `Wide (+${extras})`,
      className: 'bg-amber-500/20 text-amber-300 border-amber-500/50',
    }
  }
  if (extra === 'noball' || extra === 'no_ball') {
    const label = runsBat > 0 ? `${runsBat}nb` : 'nb'
    return {
      label,
      title: `No-ball (+${extras + runsBat})`,
      className: 'bg-amber-500/20 text-amber-300 border-amber-500/50',
    }
  }
  if (runsBat === 6) {
    return {
      label: '6',
      title: 'Six runs',
      className: 'bg-emerald-500 text-slate-950 border-emerald-300 font-extrabold shadow-sm shadow-emerald-900/50',
    }
  }
  if (runsBat === 4) {
    return {
      label: '4',
      title: 'Four runs',
      className: 'bg-sky-500 text-slate-950 border-sky-300 font-extrabold shadow-sm shadow-sky-900/50',
    }
  }
  if (runsBat === 0 && extras === 0) {
    return {
      label: '•',
      title: 'Dot ball',
      className: 'bg-slate-800 text-slate-400 border-slate-700',
    }
  }
  const total = runsBat + extras
  return {
    label: String(total),
    title: `${total} run${total === 1 ? '' : 's'}`,
    className: 'bg-slate-800 text-slate-100 border-slate-600',
  }
}

function StatusPill({ status }) {
  if (status === 'live') {
    return (
      <span
        className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-bold tracking-wide text-emerald-300 uppercase"
        aria-label="Connection status: live"
      >
        <span className="relative flex h-2 w-2" aria-hidden="true">
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
          <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
        </span>
        LIVE
      </span>
    )
  }

  if (status === 'reconnecting' || status === 'connecting') {
    return (
      <span
        className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-amber-500/40 bg-amber-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-amber-200"
        aria-label={`Connection status: ${status === 'connecting' ? 'connecting' : 'reconnecting'}`}
      >
        <span className="h-2 w-2 animate-pulse rounded-full bg-amber-400" aria-hidden="true" />
        {status === 'connecting' ? 'Connecting...' : 'Reconnecting / Catching up...'}
      </span>
    )
  }

  return (
    <span
      className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-rose-500/40 bg-rose-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-rose-300"
      aria-label="Connection status: offline"
    >
      <span className="h-2 w-2 rounded-full bg-rose-400" aria-hidden="true" />
      Offline
    </span>
  )
}

export default function Scoreboard({
  match,
  scorecard,
  balls = [],
  connectionStatus = 'connecting',
  user = null,
  onOpenAuth,
  onLogout,
  onSimulate,
  simulating = false,
}) {
  const runs = scorecard?.runs ?? 0
  const wickets = scorecard?.wickets ?? 0
  const overs = scorecard?.overs ?? '0.0'
  const runRate = Number(scorecard?.run_rate ?? 0).toFixed(2)
  const currentInnings = scorecard?.current_innings ?? match?.current_innings ?? 1
  const battingTeam = currentInnings === 1 ? (match?.team_a || 'Team A') : (match?.team_b || 'Team B')
  const title = match?.title || 'Krikbuzz Live'

  const recentBalls = balls.slice(-6)
  const isAdmin = user?.role === 'admin'

  return (
    <header className="sticky top-0 z-20 border-b border-slate-800/90 bg-slate-950/95 shadow-lg shadow-black/40 backdrop-blur">
      <div className="mx-auto w-full max-w-lg px-3 py-2.5 sm:px-4 lg:max-w-6xl">
        {/* Top row: branding / match title + status pill */}
        <div className="flex items-center justify-between gap-2">
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <span className="inline-block h-2 w-2 rounded-full bg-emerald-400" aria-hidden="true" />
              <span className="text-[10px] font-bold tracking-widest text-emerald-400 uppercase">
                Krikbuzz Live
              </span>
            </div>
            <h1 className="truncate text-sm font-semibold text-slate-100 sm:text-base">
              {title}
            </h1>
          </div>
          <StatusPill status={connectionStatus} />
        </div>

        {/* Main score row + user / admin controls */}
        <div className="mt-2 flex items-end justify-between gap-2">
          <div
            className="min-w-0"
            aria-live="polite"
            aria-atomic="true"
          >
            <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
              <span className="text-xs font-semibold tracking-wide text-slate-400 uppercase">
                {battingTeam}
              </span>
              <span className="font-mono text-2xl font-extrabold tracking-tight text-white tabular-nums sm:text-3xl">
                {runs}/{wickets}
              </span>
              <span className="font-mono text-sm font-medium text-slate-300 tabular-nums">
                ({overs} ov)
              </span>
            </div>
            <p className="text-xs text-slate-400 tabular-nums">
              CRR <span className="font-semibold text-emerald-300">{runRate}</span>
              <span className="mx-1.5 text-slate-700" aria-hidden="true">•</span>
              Inn {currentInnings}
            </p>
          </div>

          <div className="flex shrink-0 items-center gap-1.5">
            {isAdmin && (
              <button
                type="button"
                onClick={onSimulate}
                disabled={simulating}
                className="inline-flex items-center gap-1 rounded-lg bg-emerald-500 px-2.5 py-1.5 text-xs font-bold text-slate-950 transition hover:bg-emerald-400 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-400 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {simulating ? 'Bowling...' : 'Bowl Ball'}
              </button>
            )}

            {user ? (
              <div className="flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1">
                <span className="max-w-[78px] truncate text-xs font-medium text-slate-200 sm:max-w-[120px]">
                  {user.name}
                </span>
                {isAdmin && (
                  <span className="rounded bg-amber-500/20 px-1 py-0.5 text-[9px] font-bold text-amber-300 uppercase">
                    Admin
                  </span>
                )}
                <button
                  type="button"
                  onClick={onLogout}
                  aria-label="Log out"
                  className="ml-0.5 rounded px-1 py-0.5 text-[11px] font-medium text-slate-400 transition hover:bg-slate-800 hover:text-white focus-visible:outline-2 focus-visible:outline-emerald-400"
                >
                  Out
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={onOpenAuth}
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-100 transition hover:border-emerald-500/60 hover:bg-slate-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-400"
              >
                Login
              </button>
            )}
          </div>
        </div>

        {/* Recent 6 deliveries strip */}
        <div className="mt-2.5 flex items-center gap-2 border-t border-slate-800/80 pt-2">
          <span className="shrink-0 text-[10px] font-semibold tracking-wider text-slate-400 uppercase">
            Recent
          </span>
          <div
            className="flex min-w-0 items-center gap-1.5 overflow-x-auto"
            aria-label="Recent deliveries"
          >
            {recentBalls.length === 0 ? (
              <span className="text-[11px] text-slate-500">Waiting for first ball...</span>
            ) : (
              recentBalls.map((ball) => {
                const chip = formatBallChip(ball)
                return (
                  <span
                    key={ball.seq}
                    title={chip.title}
                    aria-label={`Ball ${ball.over}.${ball.ball_in_over}: ${chip.title}`}
                    className={`inline-flex h-6 min-w-6 shrink-0 items-center justify-center rounded-full border px-1.5 font-mono text-[11px] font-bold tabular-nums ${chip.className}`}
                  >
                    {chip.label}
                  </span>
                )
              })
            )}
          </div>
        </div>
      </div>
    </header>
  )
}
