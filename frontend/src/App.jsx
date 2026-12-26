import { useCallback, useEffect, useRef, useState } from 'react'
import { clearSession, getSavedUser, triggerSimulate } from './api/client'
import AskMatchPanel from './components/AskMatchPanel'
import AuthModal from './components/AuthModal'
import BallFeed from './components/BallFeed'
import ChatPanel from './components/ChatPanel'
import PredictionsPanel from './components/PredictionsPanel'
import Scoreboard from './components/Scoreboard'
import { useMatchSocket } from './hooks/useMatchSocket'

const DEMO_MATCH_ID = 'demo'

const MOBILE_TABS = [
  { id: 'feed', label: 'Live Feed' },
  { id: 'predict', label: 'Predict' },
  { id: 'chat', label: 'Chat' },
  { id: 'ask', label: 'Ask AI' },
]

const DESKTOP_SIDE_TABS = [
  { id: 'predict', label: 'Predict' },
  { id: 'chat', label: 'Chat' },
  { id: 'ask', label: 'Ask AI' },
]

function MatchCentre({ matchId, onRetry }) {
  const {
    match,
    balls,
    scorecard,
    leaderboard,
    chatMessages,
    connectionStatus,
    loading,
    error,
  } = useMatchSocket(matchId)

  const [user, setUser] = useState(() => getSavedUser())
  const [authOpen, setAuthOpen] = useState(false)
  const [activeTab, setActiveTab] = useState('feed')
  const [desktopSideTab, setDesktopSideTab] = useState('predict')
  const [simulating, setSimulating] = useState(false)
  const [actionError, setActionError] = useState('')
  const [unreadChat, setUnreadChat] = useState(0)

  const seenChatIdsRef = useRef(null)

  // Initialize seen chat IDs once initial hydration finishes so history isn't marked unread.
  useEffect(() => {
    if (loading) return

    if (seenChatIdsRef.current === null) {
      seenChatIdsRef.current = new Set(chatMessages.map((m) => m.id))
      setUnreadChat(0)
      return
    }

    const isChatVisible = activeTab === 'chat' || desktopSideTab === 'chat'
    let added = 0
    for (const msg of chatMessages) {
      if (!seenChatIdsRef.current.has(msg.id)) {
        seenChatIdsRef.current.add(msg.id)
        if (!isChatVisible) {
          added += 1
        }
      }
    }
    if (added > 0) {
      setUnreadChat((prev) => prev + added)
    }
  }, [chatMessages, loading, activeTab, desktopSideTab])

  const selectMobileTab = useCallback((tabId) => {
    setActiveTab(tabId)
    if (tabId !== 'feed') {
      setDesktopSideTab(tabId)
    }
    if (tabId === 'chat') {
      setUnreadChat(0)
    }
  }, [])

  const selectDesktopTab = useCallback((tabId) => {
    setDesktopSideTab(tabId)
    setActiveTab(tabId)
    if (tabId === 'chat') {
      setUnreadChat(0)
    }
  }, [])

  const handleTabKeyDown = (event, tabs, currentId, onSelect) => {
    const idx = tabs.findIndex((t) => t.id === currentId)
    if (idx === -1) return
    if (event.key === 'ArrowRight') {
      event.preventDefault()
      onSelect(tabs[(idx + 1) % tabs.length].id)
    } else if (event.key === 'ArrowLeft') {
      event.preventDefault()
      onSelect(tabs[(idx - 1 + tabs.length) % tabs.length].id)
    }
  }

  const handleAuthSuccess = (nextUser) => {
    setUser(nextUser)
    setActionError('')
  }

  const handleLogout = () => {
    clearSession()
    setUser(null)
  }

  const handleSimulate = async () => {
    setSimulating(true)
    setActionError('')
    try {
      await triggerSimulate(matchId)
    } catch (err) {
      if (err?.status === 401) {
        setAuthOpen(true)
      }
      setActionError(err?.message || 'Failed to simulate delivery.')
    } finally {
      setSimulating(false)
    }
  }

  const renderSideContent = (tabId) => {
    if (tabId === 'predict') {
      return (
        <PredictionsPanel
          matchId={matchId}
          match={match}
          scorecard={scorecard}
          balls={balls}
          leaderboard={leaderboard}
          user={user}
          onOpenAuth={() => setAuthOpen(true)}
        />
      )
    }
    if (tabId === 'chat') {
      return (
        <ChatPanel
          matchId={matchId}
          messages={chatMessages}
          user={user}
          onOpenAuth={() => setAuthOpen(true)}
        />
      )
    }
    return <AskMatchPanel matchId={matchId} />
  }

  return (
    <div className="min-h-screen overflow-x-clip bg-slate-950 text-slate-100">
      <Scoreboard
        match={match}
        scorecard={scorecard}
        balls={balls}
        connectionStatus={connectionStatus}
        user={user}
        onOpenAuth={() => setAuthOpen(true)}
        onLogout={handleLogout}
        onSimulate={handleSimulate}
        simulating={simulating}
      />

      <main className="mx-auto w-full max-w-lg px-3 pb-10 pt-3 sm:px-4 lg:max-w-6xl lg:pt-5">
        {/* Top-level initial loading error banner */}
        {error && (
          <div
            role="alert"
            className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-500/40 bg-rose-500/15 px-3.5 py-2.5 text-xs text-rose-200"
          >
            <span>{error}</span>
            <button
              type="button"
              onClick={onRetry}
              className="rounded-lg border border-rose-400/50 bg-rose-500/20 px-3 py-1 font-semibold text-rose-100 transition hover:bg-rose-500/30 focus-visible:outline-2 focus-visible:outline-rose-400"
            >
              Retry
            </button>
          </div>
        )}

        {/* Admin simulate action error */}
        {actionError && (
          <div
            role="alert"
            className="mb-3 flex items-center justify-between gap-2 rounded-xl border border-amber-500/40 bg-amber-500/15 px-3.5 py-2 text-xs text-amber-200"
          >
            <span>{actionError}</span>
            <button
              type="button"
              onClick={() => setActionError('')}
              aria-label="Dismiss error"
              className="rounded px-1.5 py-0.5 text-amber-200/80 hover:text-white focus-visible:outline-2 focus-visible:outline-amber-400"
            >
              ✕
            </button>
          </div>
        )}

        {/* Mobile Tab Bar (< lg) */}
        <div
          role="tablist"
          aria-label="Match centre sections"
          className="mb-3 grid grid-cols-4 gap-1 rounded-xl border border-slate-800 bg-slate-900 p-1 lg:hidden"
        >
          {MOBILE_TABS.map((tab) => {
            const selected = activeTab === tab.id
            return (
              <button
                key={tab.id}
                id={`mobile-tab-${tab.id}`}
                type="button"
                role="tab"
                aria-selected={selected}
                aria-controls={`mobile-panel-${tab.id}`}
                tabIndex={selected ? 0 : -1}
                onClick={() => selectMobileTab(tab.id)}
                onKeyDown={(e) => handleTabKeyDown(e, MOBILE_TABS, tab.id, selectMobileTab)}
                className={`relative flex items-center justify-center gap-1 rounded-lg px-1.5 py-2 text-[11px] font-semibold whitespace-nowrap transition focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-emerald-400 ${
                  selected
                    ? 'bg-emerald-500 text-slate-950 shadow'
                    : 'text-slate-400 hover:text-slate-100'
                }`}
              >
                <span>{tab.label}</span>
                {tab.id === 'chat' && unreadChat > 0 && !selected && (
                  <span
                    aria-label={`${unreadChat} unread messages`}
                    className="inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-emerald-400 px-1 font-mono text-[10px] font-bold text-slate-950 tabular-nums"
                  >
                    {unreadChat > 9 ? '9+' : unreadChat}
                  </span>
                )}
              </button>
            )
          })}
        </div>

        {/* Mobile Active Panel (< lg) */}
        <div
          id={`mobile-panel-${activeTab}`}
          role="tabpanel"
          aria-labelledby={`mobile-tab-${activeTab}`}
          className="lg:hidden"
        >
          {activeTab === 'feed' ? (
            <BallFeed balls={balls} loading={loading} />
          ) : (
            renderSideContent(activeTab)
          )}
        </div>

        {/* Desktop 2-Column Layout (>= lg): Live Feed always visible alongside Predict / Chat / Ask */}
        <div className="hidden lg:grid lg:grid-cols-12 lg:items-start lg:gap-5">
          <section className="min-w-0 lg:col-span-7" aria-label="Live ball-by-ball feed">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-bold tracking-wide text-slate-200 uppercase">
                Live Ball-by-Ball
              </h2>
              <span className="font-mono text-xs text-slate-400 tabular-nums">
                {balls.length} {balls.length === 1 ? 'delivery' : 'deliveries'}
              </span>
            </div>
            <BallFeed balls={balls} loading={loading} />
          </section>

          <aside className="min-w-0 lg:sticky lg:top-[152px] lg:col-span-5" aria-label="Match interactions">
            <div
              role="tablist"
              aria-label="Interaction panels"
              className="mb-3 grid grid-cols-3 gap-1 rounded-xl border border-slate-800 bg-slate-900 p-1"
            >
              {DESKTOP_SIDE_TABS.map((tab) => {
                const selected = desktopSideTab === tab.id
                return (
                  <button
                    key={tab.id}
                    id={`desktop-tab-${tab.id}`}
                    type="button"
                    role="tab"
                    aria-selected={selected}
                    aria-controls={`desktop-panel-${tab.id}`}
                    tabIndex={selected ? 0 : -1}
                    onClick={() => selectDesktopTab(tab.id)}
                    onKeyDown={(e) => handleTabKeyDown(e, DESKTOP_SIDE_TABS, tab.id, selectDesktopTab)}
                    className={`flex items-center justify-center gap-1.5 rounded-lg px-2 py-2 text-xs font-semibold transition focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-emerald-400 ${
                      selected
                        ? 'bg-emerald-500 text-slate-950 shadow'
                        : 'text-slate-400 hover:text-slate-100'
                    }`}
                  >
                    <span>{tab.label}</span>
                    {tab.id === 'chat' && unreadChat > 0 && !selected && (
                      <span
                        aria-label={`${unreadChat} unread messages`}
                        className="inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-emerald-400 px-1 font-mono text-[10px] font-bold text-slate-950 tabular-nums"
                      >
                        {unreadChat > 9 ? '9+' : unreadChat}
                      </span>
                    )}
                  </button>
                )
              })}
            </div>

            <div
              id={`desktop-panel-${desktopSideTab}`}
              role="tabpanel"
              aria-labelledby={`desktop-tab-${desktopSideTab}`}
            >
              {renderSideContent(desktopSideTab)}
            </div>
          </aside>
        </div>
      </main>

      <AuthModal
        isOpen={authOpen}
        onClose={() => setAuthOpen(false)}
        onSuccess={handleAuthSuccess}
      />
    </div>
  )
}

export default function App() {
  const [retryKey, setRetryKey] = useState(0)

  return (
    <MatchCentre
      key={retryKey}
      matchId={DEMO_MATCH_ID}
      onRetry={() => setRetryKey((prev) => prev + 1)}
    />
  )
}
