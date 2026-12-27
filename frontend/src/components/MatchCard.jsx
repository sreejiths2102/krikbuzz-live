import CountryBadge from './CountryBadge'

export default function MatchCard({ match, onSelect }) {
  const isLive = match?.status === 'live'
  const isCompleted = match?.status === 'completed'
  const finalCard = isCompleted ? match?.final_scorecard : null
  const inn1 = finalCard?.innings_1 || null
  const inn2 = finalCard?.innings_2 || null

  const scorecard = match?.scorecard ?? {}
  const runs = scorecard.runs ?? 0
  const wickets = scorecard.wickets ?? 0
  const overs = scorecard.overs ?? '0.0'
  const currentInnings = Number(scorecard.current_innings ?? match?.current_innings ?? 1)
  const hasBalls = Number(scorecard.legal_balls ?? 0) > 0 || runs > 0 || wickets > 0

  const codeA = match?.team_a_code || (match?.team_a || 'TA').slice(0, 3).toUpperCase()
  const codeB = match?.team_b_code || (match?.team_b || 'TB').slice(0, 3).toUpperCase()

  const findFinalInnings = (code) => {
    if (!finalCard) return null
    if (inn1?.team?.toUpperCase() === code.toUpperCase()) return inn1
    if (inn2?.team?.toUpperCase() === code.toUpperCase()) return inn2
    return null
  }

  const finalA = findFinalInnings(codeA)
  const finalB = findFinalInnings(codeB)

  const teamAScoreText = finalA
    ? `${finalA.runs}/${finalA.wickets}`
    : currentInnings === 1 && hasBalls
      ? `${runs}/${wickets}`
      : 'Yet to bat'
  const teamAOvers = finalA?.overs ?? (currentInnings === 1 && hasBalls ? overs : null)

  const teamBScoreText = finalB
    ? `${finalB.runs}/${finalB.wickets}`
    : currentInnings === 2 && hasBalls
      ? `${runs}/${wickets}`
      : 'Yet to bat'
  const teamBOvers = finalB?.overs ?? (currentInnings === 2 && hasBalls ? overs : null)

  const venueLine = [match?.match_date, match?.venue].filter(Boolean).join(' · ')

  return (
    <article
      className={`${isLive ? 'kb-card-accent' : 'kb-card'} overflow-hidden p-4 transition duration-200 hover:-translate-y-0.5 hover:shadow-[0_14px_34px_rgba(10,92,64,0.12)] sm:p-5`}
    >
      <button
        type="button"
        onClick={() => onSelect?.(match)}
        className="w-full rounded-2xl text-left focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#0A5C40]"
      >
        {/* Series + status pill */}
        <div className="flex items-center justify-between gap-2">
          <span className="min-w-0 truncate text-[11px] font-bold tracking-wide text-[#64748B] uppercase">
            {match?.series_name || 'International T20I'}
          </span>

          {isLive ? (
            <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-[#DFF6EC] px-2.5 py-0.5 text-[10px] font-extrabold tracking-wide text-[#065F46] uppercase">
              <span className="relative flex h-2 w-2" aria-hidden="true">
                <span className="animate-live-dot absolute inline-flex h-full w-full rounded-full bg-emerald-400" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-[#0A5C40]" />
              </span>
              LIVE
            </span>
          ) : (
            <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-[#081F36] px-2.5 py-0.5 text-[10px] font-extrabold tracking-wide text-[#34D399] uppercase">
              <span className="h-1.5 w-1.5 rounded-full bg-[#34D399]" aria-hidden="true" />
              FINAL
            </span>
          )}
        </div>

        {/* Teams & Scores */}
        <div className="mt-3.5 space-y-2.5">
          {/* Team A */}
          <div className="flex items-center justify-between gap-3">
            <div className="flex min-w-0 items-center gap-2.5">
              <CountryBadge code={codeA} size="sm" />
              <div className="min-w-0">
                <span className="block truncate text-sm font-extrabold text-[#0F172A]">
                  {match?.team_a || codeA}
                </span>
                <span className="text-[10px] font-bold tracking-wider text-[#94A3B8] uppercase">
                  {codeA}
                </span>
              </div>
            </div>
            <div className="shrink-0 text-right">
              <span
                className={`tabular-score text-base font-extrabold ${
                  teamAOvers ? 'text-[#0F172A]' : 'text-xs font-semibold text-[#94A3B8]'
                }`}
              >
                {teamAScoreText}
              </span>
              {teamAOvers && (
                <span className="tabular-score ml-1 text-[11px] font-semibold text-[#64748B]">
                  ({teamAOvers})
                </span>
              )}
            </div>
          </div>

          {/* Team B */}
          <div className="flex items-center justify-between gap-3">
            <div className="flex min-w-0 items-center gap-2.5">
              <CountryBadge code={codeB} size="sm" />
              <div className="min-w-0">
                <span className="block truncate text-sm font-extrabold text-[#0F172A]">
                  {match?.team_b || codeB}
                </span>
                <span className="text-[10px] font-bold tracking-wider text-[#94A3B8] uppercase">
                  {codeB}
                </span>
              </div>
            </div>
            <div className="shrink-0 text-right">
              <span
                className={`tabular-score text-base font-extrabold ${
                  teamBOvers ? 'text-[#0F172A]' : 'text-xs font-semibold text-[#94A3B8]'
                }`}
              >
                {teamBScoreText}
              </span>
              {teamBOvers && (
                <span className="tabular-score ml-1 text-[11px] font-semibold text-[#64748B]">
                  ({teamBOvers})
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Result, POTM, Date/Venue & CTA */}
        <div className="mt-3.5 border-t border-slate-100 pt-3">
          {isCompleted && (match?.result_summary || finalCard?.player_of_the_match) && (
            <div className="mb-2.5 flex flex-wrap items-center gap-1.5">
              {match?.result_summary && (
                <span className="kb-pill-mint inline-flex items-center px-2.5 py-1 text-[11px]">
                  {match.result_summary}
                </span>
              )}
              {finalCard?.player_of_the_match && (
                <span className="inline-flex items-center rounded-full bg-[#FACC15] px-2.5 py-0.5 text-[10px] font-extrabold text-[#0F172A]">
                  POTM: {finalCard.player_of_the_match}
                </span>
              )}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="min-w-0 flex-1 break-words text-[11px] font-medium text-[#64748B]">
              {venueLine || 'International Venue'}
            </p>
            <span
              className={`shrink-0 rounded-full px-3.5 py-1.5 text-[11px] font-bold whitespace-nowrap ${
                isLive
                  ? 'kb-btn-primary shadow-[0_4px_12px_rgba(10,92,64,0.26)]'
                  : 'bg-[#DFF6EC] text-[#065F46]'
              }`}
            >
              {isLive ? 'Watch Live →' : 'View Recap →'}
            </span>
          </div>
        </div>
      </button>
    </article>
  )
}
