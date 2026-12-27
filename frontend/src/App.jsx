import { useCallback, useEffect, useRef, useState } from 'react'
import { clearSession, getSavedUser, triggerSimulate } from './api/client'
import AskMatchPanel from './components/AskMatchPanel'
import AuthModal from './components/AuthModal'
import BallFeed from './components/BallFeed'
import BottomNav from './components/BottomNav'
import ChatPanel from './components/ChatPanel'
import HomePage from './components/HomePage'
import PredictionsPanel from './components/PredictionsPanel'
import Scoreboard from './components/Scoreboard'
import { useMatchSocket } from './hooks/useMatchSocket'

const MOBILE_TABS = [
  { id: 'feed', label: 'Live' },
  { id: 'predict', label: 'Predict' },
  { id: 'chat', label: 'Chat' },
  { id: 'ask', label: 'Ask AI' },
]

const DESKTOP_SIDE_TABS = [
  { id: 'predict', label: 'Predict' },
  { id: 'chat', label: 'Chat' },
  { id: 'ask', label: 'Ask AI' },
]

function parseMatchIdFromPath(pathname) {
  const match = (pathname || '/').match(/^\/match\/([^/]+)\/?$/)
  return match ? decodeURIComponent(match[1]) : null
}

function MatchCentre({
  matchId,
  initialStatus,
  user,
  onOpenAuth,
  onLogout,
  onBack,
  onRetry,
}) {
  const {
    match,
    balls,
    scorecard,
    leaderboard,
    chatMessages,
    inningsSummaries,
    connectionStatus,
    isUsingCache,
    loading,
    error,
  } = useMatchSocket(matchId, initialStatus)

  const [activeTab, setActiveTab] = useState('feed')
  const [desktopSideTab, setDesktopSideTab] = useState('predict')
  const [simulating, setSimulating] = useState(false)
  const [actionError, setActionError] = useState('')
  const [unreadChat, setUnreadChat] = useState(0)

  const seenChatIdsRef = useRef(null)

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

  const handleSimulate = async () => {
    setSimulating(true)
    setActionError('')
    try {
      await triggerSimulate(matchId)
    } catch (err) {
      if (err?.status === 401) {
        onOpenAuth()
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
          onOpenAuth={onOpenAuth}
        />
      )
    }
    if (tabId === 'chat') {
      return (
        <ChatPanel
          matchId={matchId}
          messages={chatMessages}
          user={user}
          onOpenAuth={onOpenAuth}
        />
      )
    }
    return <AskMatchPanel matchId={matchId} />
  }

  const activeDesktopIndex = Math.max(
    0,
    DESKTOP_SIDE_TABS.findIndex((t) => t.id === desktopSideTab),
  )

  return (
    <div className="min-h-screen overflow-x-clip bg-[#EDF2F7] text-[#0F172A]">
      <Scoreboard
        match={match}
        scorecard={scorecard}
        balls={balls}
        connectionStatus={connectionStatus}
        isUsingCache={isUsingCache}
        user={user}
        onBack={onBack}
        onOpenAuth={onOpenAuth}
        onLogout={onLogout}
        onSimulate={handleSimulate}
        simulating={simulating}
      />

      <main className="mx-auto w-full max-w-lg px-3 pb-28 pt-4 sm:px-4 lg:max-w-6xl lg:pb-12 lg:pt-6">
        {error && (
          <div
            role="alert"
            className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-[20px] border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-800 shadow-sm"
          >
            <span>{error}</span>
            <button
              type="button"
              onClick={onRetry}
              className="rounded-full bg-rose-600 px-3.5 py-1.5 font-bold text-white transition hover:bg-rose-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rose-600"
            >
              Retry
            </button>
          </div>
        )}

        {actionError && (
          <div
            role="alert"
            className="mb-4 flex items-center justify-between gap-2 rounded-[20px] border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs font-medium text-amber-900 shadow-sm"
          >
            <span>{actionError}</span>
            <button
              type="button"
              onClick={() => setActionError('')}
              aria-label="Dismiss error"
              className="rounded-full px-2 py-0.5 text-amber-700 hover:bg-amber-100 focus-visible:outline-2 focus-visible:outline-amber-500"
            >
              ✕
            </button>
          </div>
        )}

        {/* Mobile Active Panel (< lg) */}
        <div
          id={`mobile-panel-${activeTab}`}
          role="tabpanel"
          aria-labelledby={`mobile-tab-${activeTab}`}
          className="lg:hidden"
        >
          {activeTab === 'feed' ? (
            <BallFeed
              balls={balls}
              loading={loading}
              inningsSummaries={inningsSummaries}
              match={match}
            />
          ) : (
            renderSideContent(activeTab)
          )}
        </div>

        {/* Desktop 2-Column Layout (>= lg) */}
        <div className="hidden lg:grid lg:grid-cols-12 lg:items-start lg:gap-6">
          <section className="min-w-0 lg:col-span-7" aria-label="Live ball-by-ball feed">
            <div className="mb-3 flex items-center justify-between px-1">
              <h2 className="text-xs font-extrabold tracking-widest text-[#475569] uppercase">
                {match?.status === 'completed' ? 'Match Scorecard Summary' : 'Live Ball-by-Ball'}
              </h2>
              {match?.status !== 'completed' && (
                <span className="tabular-score rounded-full bg-white px-3 py-1 text-xs font-semibold text-[#64748B] shadow-xs">
                  {balls.length} {balls.length === 1 ? 'delivery' : 'deliveries'}
                </span>
              )}
            </div>
            <BallFeed
              balls={balls}
              loading={loading}
              inningsSummaries={inningsSummaries}
              match={match}
            />
          </section>

          <aside className="min-w-0 lg:sticky lg:top-6 lg:col-span-5" aria-label="Match interactions">
            <div
              role="tablist"
              aria-label="Interaction panels"
              className="relative mb-4 grid grid-cols-3 rounded-full bg-white p-1.5 shadow-[0_8px_24px_rgba(15,23,42,0.06)]"
            >
              <span
                aria-hidden="true"
                className="pointer-events-none absolute bottom-1.5 top-1.5 w-[calc((100%-12px)/3)] rounded-full bg-[#0A5C40] shadow-[0_6px_16px_rgba(10,92,64,0.28)] transition-transform duration-300 ease-out"
                style={{
                  left: '6px',
                  transform: `translateX(${activeDesktopIndex * 100}%)`,
                }}
              />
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
                    className={`relative z-10 flex items-center justify-center gap-1.5 rounded-full px-3 py-2 text-xs font-bold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0A5C40] ${
                      selected
                        ? 'text-white'
                        : 'text-[#64748B] hover:text-[#0F172A]'
                    }`}
                  >
                    <span>{tab.label}</span>
                    {tab.id === 'chat' && unreadChat > 0 && !selected && (
                      <span
                        aria-label={`${unreadChat} unread messages`}
                        className="tabular-score inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-[#0A5C40] px-1 text-[10px] font-bold text-white"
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

      {/* Mobile Floating White Rounded Bottom Dock (< lg) */}
      <BottomNav
        tabs={MOBILE_TABS}
        activeTab={activeTab}
        onSelect={selectMobileTab}
        onKeyDown={handleTabKeyDown}
        unreadChat={unreadChat}
      />
    </div>
  )
}

export default function App() {
  const [matchId, setMatchId] = useState(() => parseMatchIdFromPath(window.location.pathname))
  const [selectedMatchStatus, setSelectedMatchStatus] = useState(null)
  const [user, setUser] = useState(() => getSavedUser())
  const [authOpen, setAuthOpen] = useState(false)
  const [retryKey, setRetryKey] = useState(0)

  useEffect(() => {
    const handlePopState = () => {
      setMatchId(parseMatchIdFromPath(window.location.pathname))
      setSelectedMatchStatus(null)
    }
    window.addEventListener('popstate', handlePopState)
    return () => window.removeEventListener('popstate', handlePopState)
  }, [])

  const navigateHome = useCallback(() => {
    if (window.location.pathname !== '/') {
      window.history.pushState({}, '', '/')
    }
    setMatchId(null)
    setSelectedMatchStatus(null)
    window.scrollTo({ top: 0, behavior: 'auto' })
  }, [])

  const navigateToMatch = useCallback((match) => {
    if (!match?.id) return
    const nextPath = `/match/${encodeURIComponent(match.id)}`
    if (window.location.pathname !== nextPath) {
      window.history.pushState({}, '', nextPath)
    }
    setSelectedMatchStatus(match.status ?? null)
    setMatchId(match.id)
    window.scrollTo({ top: 0, behavior: 'auto' })
  }, [])

  const handleLogout = useCallback(() => {
    clearSession()
    setUser(null)
  }, [])

  return (
    <>
      {matchId ? (
        <MatchCentre
          key={`${matchId}-${retryKey}`}
          matchId={matchId}
          initialStatus={selectedMatchStatus}
          user={user}
          onOpenAuth={() => setAuthOpen(true)}
          onLogout={handleLogout}
          onBack={navigateHome}
          onRetry={() => setRetryKey((prev) => prev + 1)}
        />
      ) : (
        <HomePage
          user={user}
          onOpenAuth={() => setAuthOpen(true)}
          onLogout={handleLogout}
          onSelectMatch={navigateToMatch}
        />
      )}

      <AuthModal
        isOpen={authOpen}
        onClose={() => setAuthOpen(false)}
        onSuccess={(nextUser) => setUser(nextUser)}
      />
    </>
  )
}
