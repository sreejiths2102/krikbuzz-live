function formatStatCell(value) {
  return value === undefined || value === null || value === '' ? '—' : value
}

function FinalScorecardSummary({ match, finalCard, summaryBanner = null }) {
  const inningsList = [finalCard?.innings_1, finalCard?.innings_2].filter(Boolean)

  return (
    <div className="space-y-4" aria-label="Full scorecard summary">
      {/* Verified Result & POTM Highlight Card */}
      <section className="kb-card-accent p-4 sm:p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="text-[10px] font-extrabold tracking-widest text-[#0A5C40] uppercase">
              Verified Match Result
            </p>
            <p className="mt-0.5 text-sm font-extrabold text-[#0F172A] sm:text-base">
              {match?.result_summary || 'Final Scorecard'}
            </p>
            {(match?.match_date || match?.venue) && (
              <p className="mt-0.5 break-words text-xs font-medium text-[#64748B]">
                {[match?.match_date, match?.venue].filter(Boolean).join(' · ')}
              </p>
            )}
          </div>
          {finalCard?.player_of_the_match && (
            <span className="inline-flex shrink-0 items-center rounded-full bg-[#FACC15] px-3 py-1.5 text-xs font-extrabold text-[#0F172A] shadow-xs">
              POTM: {finalCard.player_of_the_match}
            </span>
          )}
        </div>
      </section>

      {summaryBanner}

      {/* Innings Cards */}
      {inningsList.map((inn, idx) => {
        const batters = Array.isArray(inn.top_batters) ? inn.top_batters : []
        const bowlers = Array.isArray(inn.top_bowlers) ? inn.top_bowlers : []

        return (
          <section key={`${inn.team}-${idx}`} className="kb-card overflow-hidden p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <div>
                <p className="text-[10px] font-bold tracking-wider text-[#64748B] uppercase">
                  Innings {idx + 1}
                </p>
                <h3 className="text-base font-extrabold text-[#0F172A]">
                  {inn.team}
                </h3>
              </div>
              <div className="text-right">
                <p className="tabular-score text-lg font-extrabold text-[#0F172A]">
                  {inn.runs}/{inn.wickets}{' '}
                  <span className="text-xs font-semibold text-[#64748B]">
                    ({inn.overs} ov)
                  </span>
                </p>
                <p className="tabular-score text-[11px] font-medium text-[#64748B]">
                  RR {formatStatCell(inn.run_rate)}
                  {inn.extras !== undefined && inn.extras !== null ? ` · Extras ${inn.extras}` : ''}
                </p>
              </div>
            </div>

            {/* Top Batters Table */}
            {batters.length > 0 && (
              <div className="mt-3.5">
                <h4 className="mb-1.5 text-[11px] font-extrabold tracking-wider text-[#64748B] uppercase">
                  Top Batters
                </h4>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="text-[10px] font-bold tracking-wider text-[#94A3B8] uppercase">
                      <tr>
                        <th scope="col" className="pb-1.5 pr-2">Batter</th>
                        <th scope="col" className="w-10 pb-1.5 text-right">R</th>
                        <th scope="col" className="w-10 pb-1.5 text-right">B</th>
                        <th scope="col" className="w-9 pb-1.5 text-right">4s</th>
                        <th scope="col" className="w-9 pb-1.5 text-right">6s</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {batters.map((b) => (
                        <tr key={b.name}>
                          <td className="py-2 pr-2 font-semibold text-[#0F172A]">
                            {b.name}
                            {b.not_out ? '*' : ''}
                          </td>
                          <td className="tabular-score py-2 text-right font-extrabold text-[#0A5C40]">
                            {formatStatCell(b.runs)}
                          </td>
                          <td className="tabular-score py-2 text-right text-[#64748B]">
                            {formatStatCell(b.balls)}
                          </td>
                          <td className="tabular-score py-2 text-right text-[#64748B]">
                            {formatStatCell(b.fours)}
                          </td>
                          <td className="tabular-score py-2 text-right text-[#64748B]">
                            {formatStatCell(b.sixes)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* Top Bowlers Table */}
            {bowlers.length > 0 && (
              <div className="mt-4">
                <h4 className="mb-1.5 text-[11px] font-extrabold tracking-wider text-[#64748B] uppercase">
                  Top Bowlers
                </h4>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="text-[10px] font-bold tracking-wider text-[#94A3B8] uppercase">
                      <tr>
                        <th scope="col" className="pb-1.5 pr-2">Bowler</th>
                        <th scope="col" className="w-12 pb-1.5 text-right">O</th>
                        <th scope="col" className="w-10 pb-1.5 text-right">R</th>
                        <th scope="col" className="w-10 pb-1.5 text-right">W</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {bowlers.map((bw) => (
                        <tr key={bw.name}>
                          <td className="py-2 pr-2 font-semibold text-[#0F172A]">
                            {bw.name}
                          </td>
                          <td className="tabular-score py-2 text-right text-[#64748B]">
                            {formatStatCell(bw.overs)}
                          </td>
                          <td className="tabular-score py-2 text-right text-[#64748B]">
                            {formatStatCell(bw.runs)}
                          </td>
                          <td className="tabular-score py-2 text-right font-extrabold text-[#0A5C40]">
                            {formatStatCell(bw.wickets)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </section>
        )
      })}
    </div>
  )
}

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
      badgeClass: 'bg-rose-500 text-white shadow-sm shadow-rose-500/30',
      labelClass: 'bg-rose-50 text-rose-700',
    }
  }

  if (extra === 'wide') {
    return {
      badge: extras > 1 ? `${extras}W` : 'WD',
      label: `Wide (+${extras})`,
      badgeClass: 'bg-[#FEF3C7] text-amber-900 border border-amber-200',
      labelClass: 'bg-amber-50 text-amber-800',
    }
  }

  if (extra === 'noball' || extra === 'no_ball') {
    return {
      badge: runsBat > 0 ? `${runsBat}N` : 'NB',
      label: `No-ball (+${totalRuns})`,
      badgeClass: 'bg-[#FEF3C7] text-amber-900 border border-amber-200',
      labelClass: 'bg-amber-50 text-amber-800',
    }
  }

  if (extra === 'bye' || extra === 'legbye' || extra === 'leg_bye') {
    const tag = extra === 'bye' ? 'B' : 'LB'
    return {
      badge: `${extras}${tag}`,
      label: `${extra === 'bye' ? 'Bye' : 'Leg bye'} (+${extras})`,
      badgeClass: 'bg-amber-50 text-amber-800 border border-amber-200/80',
      labelClass: 'bg-amber-50 text-amber-800',
    }
  }

  if (runsBat === 6) {
    return {
      badge: '6',
      label: 'SIX!',
      badgeClass: 'bg-[#0A5C40] text-white shadow-sm shadow-emerald-900/25',
      labelClass: 'bg-[#DFF6EC] text-[#065F46]',
    }
  }

  if (runsBat === 4) {
    return {
      badge: '4',
      label: 'FOUR!',
      badgeClass: 'bg-[#0284C7] text-white shadow-sm shadow-sky-600/25',
      labelClass: 'bg-sky-50 text-sky-800',
    }
  }

  if (totalRuns === 0) {
    return {
      badge: '•',
      label: 'Dot ball',
      badgeClass: 'bg-slate-100 text-slate-500 border border-slate-200/80',
      labelClass: 'bg-slate-100 text-slate-600',
    }
  }

  return {
    badge: String(totalRuns),
    label: `${totalRuns} run${totalRuns === 1 ? '' : 's'}`,
    badgeClass: 'bg-[#EDF2F7] text-[#0F172A] border border-slate-200',
    labelClass: 'bg-slate-100 text-slate-700',
  }
}

export default function BallFeed({
  balls = [],
  loading = false,
  inningsSummaries = {},
  match = null,
}) {
  const isCompletedWithSummary =
    match?.status === 'completed' && Boolean(match?.final_scorecard)

  const effectiveSummaries =
    Object.keys(inningsSummaries || {}).length > 0
      ? inningsSummaries
      : (match?.innings_summaries || {})

  const summaryEntries = Object.entries(effectiveSummaries)
    .filter(([, highlights]) => Array.isArray(highlights) && highlights.length > 0)
    .sort(([a], [b]) => Number(b) - Number(a))

  const summaryBanner =
    summaryEntries.length > 0 ? (
      <div className="mb-3 space-y-3">
        {summaryEntries.map(([inningsKey, highlights]) => (
          <section
            key={inningsKey}
            aria-label={`Innings ${inningsKey} summary highlights`}
            className="kb-card-accent p-4"
          >
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-xs font-extrabold tracking-wide text-[#0A5C40] uppercase sm:text-sm">
                Innings Summary — Top 3 Highlights
              </h3>
              <span className="shrink-0 rounded-full bg-[#0A5C40] px-2.5 py-0.5 text-[10px] font-bold text-white uppercase">
                Inn {inningsKey}
              </span>
            </div>
            <ol className="mt-3 space-y-2">
              {highlights.slice(0, 3).map((point, idx) => (
                <li
                  key={idx}
                  className="flex items-start gap-2.5 text-xs leading-relaxed text-[#0F172A] sm:text-sm"
                >
                  <span className="tabular-score mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#DFF6EC] text-[11px] font-extrabold text-[#065F46]">
                    {idx + 1}
                  </span>
                  <span>{point}</span>
                </li>
              ))}
            </ol>
          </section>
        ))}
      </div>
    ) : null

  if (loading) {
    return (
      <div className="space-y-3" aria-busy="true" aria-label="Loading ball-by-ball feed">
        {[0, 1, 2, 3].map((idx) => (
          <div key={idx} className="kb-card animate-pulse p-4">
            <div className="flex items-start gap-3">
              <div className="h-10 w-10 shrink-0 rounded-full bg-[#DFF6EC]" />
              <div className="min-w-0 flex-1 space-y-2.5">
                <div className="h-3.5 w-2/3 rounded-full bg-slate-200" />
                <div className="h-8 w-full rounded-2xl bg-[#EDF2F7]" />
              </div>
            </div>
          </div>
        ))}
      </div>
    )
  }

  if (isCompletedWithSummary && balls.length === 0) {
    return (
      <FinalScorecardSummary
        match={match}
        finalCard={match.final_scorecard}
        summaryBanner={summaryBanner}
      />
    )
  }

  if (!balls.length) {
    return (
      <>
        {summaryBanner}
        <div role="status" className="kb-card px-5 py-12 text-center">
          <p className="text-sm font-bold text-[#0F172A]">
            Waiting for the first delivery...
          </p>
          <p className="mt-1 text-xs text-[#64748B]">
            Live balls and AI commentary will appear here as soon as the bowler runs in.
          </p>
        </div>
      </>
    )
  }

  const orderedBalls = [...balls].sort((a, b) => Number(b.seq) - Number(a.seq))

  return (
    <div>
      {summaryBanner}
      <ul aria-label="Ball-by-ball commentary feed" className="space-y-3">
        {orderedBalls.map((ball, idx) => {
          const meta = getOutcomeMeta(ball)
          const displayOver = Math.max(0, Number(ball.over ?? 1) - 1)
          const overLabel = `${displayOver}.${ball.ball_in_over ?? 1}`
          const hasCommentary =
            typeof ball.commentary === 'string' && ball.commentary.trim().length > 0
          const isLatest = idx === 0

          return (
            <li
              key={ball.seq}
              className={`${isLatest ? 'kb-card-accent animate-ball-in' : 'kb-card'} p-3.5 transition sm:p-4`}
            >
              <div className="flex items-start gap-3">
                <div className="flex shrink-0 flex-col items-center gap-1.5">
                  <span
                    aria-label={meta.label}
                    className={`tabular-score inline-flex h-10 w-10 items-center justify-center rounded-full text-xs font-extrabold ${meta.badgeClass}`}
                  >
                    {meta.badge}
                  </span>
                  <span className="tabular-score rounded-full bg-[#DFF6EC] px-2 py-0.5 text-[11px] font-bold text-[#065F46]">
                    {overLabel}
                  </span>
                </div>

                <div className="min-w-0 flex-1">
                  <div className="flex items-start justify-between gap-2">
                    <p className="min-w-0 text-sm font-bold leading-snug text-[#0F172A]">
                      {ball.bowler}{' '}
                      <span className="font-medium text-[#64748B]">to</span>{' '}
                      {ball.batter}
                    </p>
                    <span
                      className={`mt-0.5 shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-bold whitespace-nowrap ${meta.labelClass}`}
                    >
                      {meta.label}
                    </span>
                  </div>

                  {hasCommentary ? (
                    <p className="mt-2 rounded-2xl bg-[#F1F5F9] px-3 py-2 text-xs leading-relaxed text-[#334155] sm:text-sm">
                      {ball.commentary}
                    </p>
                  ) : (
                    <p className="mt-2 animate-pulse rounded-2xl bg-[#F1F5F9] px-3 py-2 text-xs font-medium italic text-[#64748B]">
                      AI commentary incoming...
                    </p>
                  )}
                </div>
              </div>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
