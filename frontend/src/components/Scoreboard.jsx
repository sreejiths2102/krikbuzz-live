import { useEffect, useState } from 'react'
import { CountryFlag } from './CountryBadge'
import TopBar from './TopBar'

function formatBallChip(ball) {
  if (!ball) {
    return { label: '·', title: 'No ball', className: 'bg-white/10 text-white/50 border-white/15' }
  }

  const extra = (ball.extra_type || '').toLowerCase()
  const runsBat = Number(ball.runs_bat ?? 0)
  const extras = Number(ball.extras ?? 0)

  if (ball.is_wicket) {
    return {
      label: 'W',
      title: `Wicket (${ball.wicket_kind || 'out'})`,
      className: 'bg-rose-500 text-white border-rose-300 shadow-md shadow-rose-950/40',
      event: 'WICKET!',
      eventClass: 'bg-rose-500 text-white animate-celebrate-wicket',
    }
  }
  if (extra === 'wide') {
    const label = extras > 1 ? `${extras}W` : 'WD'
    return {
      label,
      title: `Wide (+${extras})`,
      className: 'bg-[#FACC15] text-[#0F172A] border-amber-200',
    }
  }
  if (extra === 'noball' || extra === 'no_ball') {
    const label = runsBat > 0 ? `${runsBat}N` : 'NB'
    return {
      label,
      title: `No-ball (+${extras + runsBat})`,
      className: 'bg-[#FACC15] text-[#0F172A] border-amber-200',
    }
  }
  if (runsBat === 6) {
    return {
      label: '6',
      title: 'Six runs',
      className: 'bg-[#34D399] text-[#030E1C] border-[#6EE7B7] font-extrabold shadow-md shadow-emerald-950/35',
      event: 'SIX!',
      eventClass: 'bg-[#34D399] text-[#030E1C] animate-celebrate-six',
    }
  }
  if (runsBat === 4) {
    return {
      label: '4',
      title: 'Four runs',
      className: 'bg-sky-300 text-[#030E1C] border-sky-100 font-extrabold shadow-md shadow-sky-950/30',
      event: 'FOUR!',
      eventClass: 'bg-sky-300 text-[#030E1C] animate-celebrate-four',
    }
  }
  if (runsBat === 0 && extras === 0) {
    return {
      label: '•',
      title: 'Dot ball',
      className: 'bg-white/10 text-white/75 border-white/15',
    }
  }
  const total = runsBat + extras
  return {
    label: String(total),
    title: `${total} run${total === 1 ? '' : 's'}`,
    className: 'bg-white/15 text-white border-white/25',
  }
}

function CalendarIcon({ className = 'h-3.5 w-3.5' }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      <rect x="3" y="4" width="18" height="18" rx="3" />
      <line x1="16" y1="2" x2="16" y2="6" />
      <line x1="8" y1="2" x2="8" y2="6" />
      <line x1="3" y1="10" x2="21" y2="10" />
    </svg>
  )
}

function StatusPill({ status, isUsingCache = false, variant = 'top' }) {
  const isCard = variant === 'card'

  if (status === 'completed') {
    return isCard ? (
      <span
        className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-white/15 bg-[#081F36]/80 px-3 py-1 text-[11px] font-extrabold tracking-wide text-white uppercase"
        aria-label="Match status: final"
      >
        <span className="h-2 w-2 rounded-full bg-[#34D399]" aria-hidden="true" />
        FINAL
      </span>
    ) : (
      <span
        className="inline-flex shrink-0 items-center rounded-full bg-[#7DF2BA] px-3.5 py-1 text-[11px] font-extrabold tracking-wide text-[#053526] uppercase shadow-sm"
        aria-label="Match status: final"
      >
        FINAL
      </span>
    )
  }

  if (status === 'live' && !isUsingCache) {
    return (
      <span
        className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-extrabold tracking-wide uppercase ${
          isCard
            ? 'border border-[#34D399]/35 bg-[#081F36]/80 text-[#34D399]'
            : 'bg-[#34D399] text-[#030E1C] shadow-sm'
        }`}
        aria-label="Connection status: live"
      >
        <span className="relative flex h-2 w-2" aria-hidden="true">
          <span className={`animate-live-dot absolute inline-flex h-full w-full rounded-full ${isCard ? 'bg-[#34D399]' : 'bg-[#064E3B]'}`} />
          <span className={`relative inline-flex h-2 w-2 rounded-full ${isCard ? 'bg-[#34D399]' : 'bg-[#064E3B]'}`} />
        </span>
        LIVE
      </span>
    )
  }

  if (status === 'offline' && isUsingCache) {
    return (
      <span
        className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-rose-100 px-2.5 py-1 text-[10px] font-bold text-rose-800 sm:text-[11px]"
        aria-label="Connection status: offline, showing cached scorecard"
      >
        <span className="h-2 w-2 shrink-0 rounded-full bg-rose-500" aria-hidden="true" />
        Offline — Cached
      </span>
    )
  }

  if (status === 'reconnecting' || status === 'connecting') {
    return (
      <span
        className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-amber-100 px-2.5 py-1 text-[11px] font-bold text-amber-900"
        aria-label={`Connection status: ${status === 'connecting' ? 'connecting' : 'catching up'}`}
      >
        <span className="h-2 w-2 animate-pulse rounded-full bg-amber-500" aria-hidden="true" />
        {status === 'connecting' ? 'Connecting...' : 'Catching up...'}
      </span>
    )
  }

  return (
    <span
      className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-rose-100 px-2.5 py-1 text-[11px] font-bold text-rose-800"
      aria-label="Connection status: offline"
    >
      <span className="h-2 w-2 rounded-full bg-rose-500" aria-hidden="true" />
      Offline
    </span>
  )
}

export default function Scoreboard({
  match,
  scorecard,
  balls = [],
  connectionStatus = 'connecting',
  isUsingCache = false,
  user = null,
  onBack,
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
  const title = match?.team_a && match?.team_b ? `${match.team_a} vs ${match.team_b}` : (match?.title || 'Krikbuzz Live')
  const seriesSubtitle = match?.series_name || 'International T20I'
  const isCompleted = match?.status === 'completed' || connectionStatus === 'completed'
  const effectiveStatus = isCompleted ? 'completed' : connectionStatus

  const recentBalls = balls.slice(-6)
  const latestBall = recentBalls.length > 0 ? recentBalls[recentBalls.length - 1] : null
  const latestMeta = latestBall ? formatBallChip(latestBall) : null
  const finalCard = isCompleted ? match?.final_scorecard : null
  const inn1 = finalCard?.innings_1 || null
  const inn2 = finalCard?.innings_2 || null
  const metaSubtitle = [match?.match_date, match?.venue].filter(Boolean).join(' · ')

  const [flashBadge, setFlashBadge] = useState(null)

  useEffect(() => {
    if (!latestBall?.seq || !latestMeta?.event) {
      setFlashBadge(null)
      return undefined
    }
    setFlashBadge({ seq: latestBall.seq, text: latestMeta.event, className: latestMeta.eventClass })
    const timer = window.setTimeout(() => {
      setFlashBadge(null)
    }, 2800)
    return () => window.clearTimeout(timer)
  }, [latestBall?.seq, latestMeta?.event, latestMeta?.eventClass])

  return (
    <header className="stadium-header rounded-b-[32px] pb-6 pt-4 text-white shadow-[0_14px_34px_rgba(3,14,28,0.28)]">
      <div className="mx-auto w-full max-w-lg px-3.5 sm:px-4 lg:max-w-6xl">
        {/* Shared Brand & Auth TopBar */}
        <TopBar
          user={user}
          onLogoClick={onBack}
          onOpenAuth={onOpenAuth}
          onLogout={onLogout}
          onSimulate={onSimulate}
          simulating={simulating}
          showBowl={!isCompleted}
        />

        {/* Back & Status Sub-pills */}
        <div className="mt-4 flex flex-wrap items-center gap-2">
          {onBack && (
            <button
              type="button"
              onClick={onBack}
              className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3.5 py-1.5 text-xs font-semibold text-white backdrop-blur-md transition hover:bg-white/20 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#34D399]"
            >
              <span aria-hidden="true">←</span>
              <span>All Matches</span>
            </button>
          )}
          <StatusPill status={effectiveStatus} isUsingCache={isUsingCache} variant="top" />
        </div>

        {/* Frosted Match Glass Card */}
        <div className="kb-glass-card mt-3.5 p-4 sm:p-5">
          {/* Card Header */}
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <h1 className="truncate text-base font-extrabold text-white sm:text-lg">
                {title}
              </h1>
              <p className="mt-0.5 truncate text-xs font-medium text-slate-300">
                {seriesSubtitle}
              </p>
            </div>
            <StatusPill status={effectiveStatus} isUsingCache={isUsingCache} variant="card" />
          </div>

          {/* Completed Match Dual Score Boxes */}
          {isCompleted && finalCard ? (
            <div className="mt-4" aria-live="polite">
              <div className="grid grid-cols-2 gap-2.5">
                {[inn1, inn2].filter(Boolean).map((inn) => (
                  <div
                    key={inn.team}
                    className="rounded-2xl border border-white/10 bg-white/[0.06] px-3 py-2.5"
                  >
                    <div className="flex items-center gap-2">
                      <CountryFlag code={inn.team} className="h-3.5 w-5" />
                      <p className="text-xs font-bold tracking-wider text-slate-200 uppercase">
                        {inn.team}
                      </p>
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-baseline gap-1.5">
                      <span className="tabular-score text-2xl font-extrabold leading-none text-white sm:text-3xl">
                        {inn.runs}/{inn.wickets}
                      </span>
                      <span className="tabular-score text-xs font-medium text-slate-300">
                        ({inn.overs})
                      </span>
                    </div>
                  </div>
                ))}
              </div>

              {/* Result & POTM Pills */}
              <div className="mt-3 flex flex-wrap items-center gap-2">
                {match?.result_summary && (
                  <span className="inline-flex items-center rounded-full bg-[#ECFDF5] px-3.5 py-1.5 text-xs font-bold text-[#064E3B] shadow-xs">
                    {match.result_summary}
                  </span>
                )}
                {finalCard.player_of_the_match && (
                  <span className="inline-flex items-center rounded-full bg-[#FACC15] px-3.5 py-1.5 text-xs font-extrabold text-[#0F172A] shadow-xs">
                    POTM: {finalCard.player_of_the_match}
                  </span>
                )}
              </div>

              {metaSubtitle && (
                <p className="mt-3 flex items-center gap-1.5 text-xs font-medium text-slate-300">
                  <CalendarIcon className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                  <span className="break-words">{metaSubtitle}</span>
                </p>
              )}
            </div>
          ) : (
            /* Live Match Hero Score Readout */
            <div className="mt-4 flex flex-wrap items-end justify-between gap-3">
              <div aria-live="polite" aria-atomic="true" className="min-w-0">
                <p className="text-[11px] font-bold tracking-wider text-[#34D399] uppercase">
                  {battingTeam} · Innings {currentInnings}
                </p>
                <div className="mt-1 flex flex-wrap items-center gap-2.5">
                  <span className="tabular-score text-4xl font-extrabold leading-none tracking-tight text-white sm:text-5xl">
                    {runs}/{wickets}
                  </span>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="tabular-score rounded-full border border-white/15 bg-white/10 px-2.5 py-1 text-xs font-bold text-white">
                      {overs} ov
                    </span>
                    <span className="tabular-score rounded-full border border-white/15 bg-white/10 px-2.5 py-1 text-xs font-bold text-emerald-200">
                      CRR {runRate}
                    </span>
                  </div>
                </div>
                {isCompleted && match?.result_summary && (
                  <p className="mt-2.5 inline-flex rounded-full bg-[#ECFDF5] px-3 py-1 text-xs font-bold text-[#064E3B]">
                    {match.result_summary}
                  </p>
                )}
              </div>

              {flashBadge && !isCompleted && (
                <span
                  key={flashBadge.seq}
                  role="status"
                  aria-live="assertive"
                  className={`inline-flex shrink-0 items-center rounded-full px-3.5 py-1 text-xs font-extrabold tracking-wide shadow-lg ${flashBadge.className}`}
                >
                  {flashBadge.text}
                </span>
              )}
            </div>
          )}

          {/* Circular Recent 6 Balls Strip */}
          {(!isCompleted || recentBalls.length > 0) && (
            <div className="mt-4 flex items-center gap-2.5 border-t border-white/10 pt-3">
              <span className="shrink-0 text-[10px] font-bold tracking-wider text-slate-300 uppercase">
                Recent
              </span>
              <div
                className="flex min-w-0 items-center gap-2 overflow-x-auto py-0.5"
                aria-label="Recent deliveries"
              >
                {recentBalls.length === 0 ? (
                  <span className="text-xs text-slate-300/80">Waiting for first ball...</span>
                ) : (
                  recentBalls.map((ball, idx) => {
                    const chip = formatBallChip(ball)
                    const isNewestBoundary =
                      idx === recentBalls.length - 1 &&
                      flashBadge?.seq === ball.seq &&
                      Boolean(chip.event)

                    const celebrateClass = isNewestBoundary
                      ? ball.is_wicket
                        ? 'animate-celebrate-wicket'
                        : Number(ball.runs_bat) === 6
                          ? 'animate-celebrate-six'
                          : 'animate-celebrate-four'
                      : ''

                    return (
                      <span
                        key={ball.seq}
                        title={chip.title}
                        aria-label={`Ball ${Math.max(0, Number(ball.over ?? 1) - 1)}.${ball.ball_in_over ?? 1}: ${chip.title}`}
                        className={`tabular-score inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full border text-xs font-bold transition ${chip.className} ${celebrateClass}`}
                      >
                        {chip.label}
                      </span>
                    )
                  })
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  )
}
