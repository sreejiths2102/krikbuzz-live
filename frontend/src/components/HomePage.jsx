import { useCallback, useEffect, useState } from 'react'
import { getMatches } from '../api/client'
import MatchCard from './MatchCard'
import TopBar from './TopBar'

const POLL_INTERVAL_MS = 5000

export default function HomePage({
  user = null,
  onOpenAuth,
  onLogout,
  onSelectMatch,
}) {
  const [matches, setMatches] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState('all')

  const fetchMatches = useCallback(async (isInitial = false) => {
    try {
      const data = await getMatches()
      if (Array.isArray(data)) {
        setMatches(data)
        setError('')
      }
    } catch (err) {
      if (isInitial) {
        setError(err?.message || 'Could not load matches right now.')
      }
    } finally {
      if (isInitial) {
        setLoading(false)
      }
    }
  }, [])

  useEffect(() => {
    void fetchMatches(true)
    const interval = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        void fetchMatches(false)
      }
    }, POLL_INTERVAL_MS)
    return () => window.clearInterval(interval)
  }, [fetchMatches])

  const liveMatches = matches.filter((m) => m.status === 'live')
  const completedMatches = matches.filter((m) => m.status === 'completed')

  const filterTabs = [
    { id: 'all', label: 'All' },
    { id: 'live', label: `Live (${liveMatches.length})` },
    { id: 'completed', label: `Completed (${completedMatches.length})` },
  ]
  const activeFilterIndex = Math.max(
    0,
    filterTabs.findIndex((t) => t.id === filter),
  )

  const handleTabKeyDown = (event) => {
    if (event.key === 'ArrowRight') {
      event.preventDefault()
      setFilter(filterTabs[(activeFilterIndex + 1) % filterTabs.length].id)
    } else if (event.key === 'ArrowLeft') {
      event.preventDefault()
      setFilter(filterTabs[(activeFilterIndex - 1 + filterTabs.length) % filterTabs.length].id)
    }
  }

  return (
    <div className="min-h-screen overflow-x-clip bg-[#EDF2F7] text-[#0F172A]">
      {/* Night-Stadium Navy Header */}
      <header className="stadium-header rounded-b-[32px] pb-6 pt-4 text-white shadow-[0_14px_34px_rgba(3,14,28,0.28)]">
        <div className="mx-auto w-full max-w-lg px-4 lg:max-w-5xl">
          <TopBar
            user={user}
            onLogoClick={() => setFilter('all')}
            onOpenAuth={onOpenAuth}
            onLogout={onLogout}
          />

          <div className="kb-glass-card mt-4 p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="inline-flex items-center gap-1.5 rounded-full bg-[#34D399]/15 px-2.5 py-0.5 text-[10px] font-extrabold tracking-wider text-[#34D399] uppercase ring-1 ring-[#34D399]/30">
                  <span className="h-1.5 w-1.5 rounded-full bg-[#34D399]" aria-hidden="true" />
                  International Match Centre
                </p>
                <h1 className="mt-2 text-xl font-extrabold tracking-tight text-white sm:text-2xl">
                  Live Cricket & AI Stats
                </h1>
                <p className="mt-0.5 text-xs font-medium text-slate-300">
                  Ball-by-ball commentary, over predictions & grounded match Q&A
                </p>
              </div>

              <div className="flex shrink-0 items-center gap-2">
                <div className="rounded-2xl border border-white/10 bg-white/[0.06] px-3.5 py-2 text-center">
                  <p className="tabular-score text-lg font-extrabold leading-none text-[#34D399]">
                    {liveMatches.length}
                  </p>
                  <p className="mt-1 text-[10px] font-semibold tracking-wider text-slate-300 uppercase">
                    Live
                  </p>
                </div>
                <div className="rounded-2xl border border-white/10 bg-white/[0.06] px-3.5 py-2 text-center">
                  <p className="tabular-score text-lg font-extrabold leading-none text-white">
                    {completedMatches.length}
                  </p>
                  <p className="mt-1 text-[10px] font-semibold tracking-wider text-slate-300 uppercase">
                    Final
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-lg px-3 pb-14 pt-5 sm:px-4 lg:max-w-5xl lg:pt-6">
        {/* Crisp White Pill Filter Tabs */}
        <div
          role="tablist"
          aria-label="Filter international matches"
          className="relative mb-5 grid grid-cols-3 rounded-full bg-white p-1.5 shadow-[0_8px_24px_rgba(15,23,42,0.06)]"
        >
          <span
            aria-hidden="true"
            className="pointer-events-none absolute bottom-1.5 top-1.5 w-[calc((100%-12px)/3)] rounded-full bg-[#0A5C40] shadow-[0_6px_16px_rgba(10,92,64,0.28)] transition-transform duration-300 ease-out"
            style={{
              left: '6px',
              transform: `translateX(${activeFilterIndex * 100}%)`,
            }}
          />
          {filterTabs.map((tab) => {
            const selected = filter === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={selected}
                tabIndex={selected ? 0 : -1}
                onClick={() => setFilter(tab.id)}
                onKeyDown={handleTabKeyDown}
                className={`relative z-10 rounded-full px-2 py-2 text-xs font-bold whitespace-nowrap transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0A5C40] ${selected ? 'text-white' : 'text-[#64748B] hover:text-[#0F172A]'
                  }`}
              >
                {tab.label}
              </button>
            )
          })}
        </div>

        {/* Error Banner */}
        {error && (
          <div
            role="alert"
            className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-[20px] border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-800"
          >
            <span>{error}</span>
            <button
              type="button"
              onClick={() => {
                setLoading(true)
                void fetchMatches(true)
              }}
              className="rounded-full bg-rose-600 px-3.5 py-1.5 font-bold text-white transition hover:bg-rose-700 focus-visible:outline-2 focus-visible:outline-rose-600"
            >
              Retry
            </button>
          </div>
        )}

        {/* Loading Skeleton */}
        {loading ? (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2" aria-busy="true" aria-label="Loading matches">
            {[0, 1, 2, 3].map((idx) => (
              <div key={idx} className="kb-card animate-pulse p-5">
                <div className="flex justify-between">
                  <div className="h-3 w-1/2 rounded-full bg-slate-200" />
                  <div className="h-5 w-14 rounded-full bg-[#DFF6EC]" />
                </div>
                <div className="mt-4 space-y-3">
                  <div className="flex items-center gap-3">
                    <div className="h-9 w-9 rounded-full bg-slate-200" />
                    <div className="h-4 w-32 rounded-full bg-slate-200" />
                  </div>
                  <div className="flex items-center gap-3">
                    <div className="h-9 w-9 rounded-full bg-slate-200" />
                    <div className="h-4 w-28 rounded-full bg-slate-200" />
                  </div>
                </div>
                <div className="mt-4 h-7 w-full rounded-full bg-[#EDF2F7]" />
              </div>
            ))}
          </div>
        ) : (
          <div className="space-y-6">
            {(filter === 'all' || filter === 'live') && liveMatches.length > 0 && (
              <section aria-labelledby="live-internationals-heading">
                <div className="mb-3 flex items-center justify-between px-1">
                  <h2
                    id="live-internationals-heading"
                    className="text-xs font-extrabold tracking-widest text-[#475569] uppercase"
                  >
                    Live Internationals
                  </h2>
                  <span className="tabular-score inline-flex items-center gap-1.5 rounded-full bg-[#DFF6EC] px-2.5 py-0.5 text-[11px] font-bold text-[#065F46]">
                    <span className="h-1.5 w-1.5 rounded-full bg-[#0A5C40]" aria-hidden="true" />
                    {liveMatches.length} Live
                  </span>
                </div>
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  {liveMatches.map((match) => (
                    <MatchCard key={match.id} match={match} onSelect={onSelectMatch} />
                  ))}
                </div>
              </section>
            )}

            {(filter === 'all' || filter === 'completed') && completedMatches.length > 0 && (
              <section aria-labelledby="recent-results-heading">
                <div className="mb-3 flex items-center justify-between px-1">
                  <h2
                    id="recent-results-heading"
                    className="text-xs font-extrabold tracking-widest text-[#475569] uppercase"
                  >
                    Recent Results
                  </h2>
                  <span className="tabular-score rounded-full bg-white px-2.5 py-0.5 text-[11px] font-bold text-[#0A5C40] shadow-xs">
                    {completedMatches.length} Final
                  </span>
                </div>
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  {completedMatches.map((match) => (
                    <MatchCard key={match.id} match={match} onSelect={onSelectMatch} />
                  ))}
                </div>
              </section>
            )}

            {matches.length === 0 && !error && (
              <div className="kb-card px-5 py-12 text-center">
                <p className="text-sm font-bold text-[#0F172A]">No matches found</p>
                <p className="mt-1 text-xs text-[#64748B]">
                  International fixtures will appear here once seeded.
                </p>
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  )
}
