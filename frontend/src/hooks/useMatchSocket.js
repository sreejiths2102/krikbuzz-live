import { useCallback, useEffect, useRef, useState } from 'react'
import {
  getBalls,
  getChatHistory,
  getLeaderboard,
  getMatches,
} from '../api/client'

const LAST_SEQ_PREFIX = 'krikbuzz_last_seq_'
const OFFLINE_CACHE_PREFIX = 'krikbuzz_offline_cache_'
const OFFLINE_RECENT_BALLS_LIMIT = 12
const MIN_BACKOFF_MS = 1000
const MAX_BACKOFF_MS = 10000
const WS_PING_INTERVAL_MS = 25000

function getLastSeqKey(matchId) {
  return `${LAST_SEQ_PREFIX}${matchId}`
}

function getOfflineCacheKey(matchId) {
  return `${OFFLINE_CACHE_PREFIX}${matchId}`
}

function readOfflineCache(matchId) {
  try {
    const raw = window.localStorage.getItem(getOfflineCacheKey(matchId))
    if (!raw) return null
    const parsed = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object') return null
    return {
      match: parsed.match ?? null,
      scorecard: parsed.scorecard ?? null,
      balls: Array.isArray(parsed.balls) ? parsed.balls : [],
      savedAt: parsed.savedAt ?? null,
    }
  } catch {
    return null
  }
}

function writeOfflineCache(matchId, { match, scorecard, balls }) {
  try {
    const recentBalls = Array.isArray(balls) ? balls.slice(-OFFLINE_RECENT_BALLS_LIMIT) : []
    window.localStorage.setItem(
      getOfflineCacheKey(matchId),
      JSON.stringify({
        match: match ?? null,
        scorecard: scorecard ?? null,
        balls: recentBalls,
        savedAt: new Date().toISOString(),
      }),
    )
  } catch {
    // Ignore storage quota/privacy errors.
  }
}

function readStoredSeq(matchId) {
  try {
    const raw = window.localStorage.getItem(getLastSeqKey(matchId))
    const parsed = raw !== null ? Number.parseInt(raw, 10) : 0
    return Number.isFinite(parsed) && parsed > 0 ? parsed : 0
  } catch {
    return 0
  }
}

function writeStoredSeq(matchId, seq) {
  try {
    const safeSeq = Number.isFinite(seq) && seq >= 0 ? Math.trunc(seq) : 0
    window.localStorage.setItem(getLastSeqKey(matchId), String(safeSeq))
  } catch {
    // Ignore storage errors.
  }
}

function buildWsUrl(matchId, since) {
  const safeSince = Number.isFinite(since) && since >= 0 ? Math.trunc(since) : 0
  const envWsBase = (
    import.meta.env?.VITE_WS_URL ||
    import.meta.env?.VITE_WS_BASE_URL ||
    ''
  ).replace(/\/+$/, '')
  if (envWsBase) {
    return `${envWsBase}/ws?matchId=${encodeURIComponent(matchId)}&since=${safeSince}`
  }

  const envApiBase = (
    import.meta.env?.VITE_API_URL ||
    import.meta.env?.VITE_API_BASE_URL ||
    ''
  ).replace(/\/+$/, '')
  if (envApiBase) {
    try {
      const parsed = new URL(envApiBase)
      const proto = parsed.protocol === 'https:' ? 'wss:' : 'ws:'
      return `${proto}//${parsed.host}/ws?matchId=${encodeURIComponent(matchId)}&since=${safeSince}`
    } catch {
      // Fall back to current window origin.
    }
  }

  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${proto}//${window.location.host}/ws?matchId=${encodeURIComponent(matchId)}&since=${safeSince}`
}

function mergeBallsSorted(existing, incomingList, pendingCommentary) {
  const bySeq = new Map()

  for (const ball of existing) {
    bySeq.set(Number(ball.seq), ball)
  }

  for (const ball of incomingList) {
    const seq = Number(ball.seq)
    const prev = bySeq.get(seq)
    const commentary =
      ball.commentary ??
      prev?.commentary ??
      pendingCommentary.get(seq) ??
      null

    if (commentary !== null && pendingCommentary.has(seq)) {
      pendingCommentary.delete(seq)
    }

    bySeq.set(seq, {
      ...prev,
      ...ball,
      seq,
      commentary,
    })
  }

  return Array.from(bySeq.values()).sort((a, b) => a.seq - b.seq)
}

/**
 * Manage initial REST hydration, live WebSocket streaming, gap-free reconnect
 * replay, and state synchronization for a single cricket match.
 *
 * When `matchStatus === "completed"` (or the hydrated match is completed),
 * opening a WebSocket is skipped cleanly.
 *
 * @param {string} matchId
 * @param {string | null} [matchStatus=null]
 */
export function useMatchSocket(matchId, matchStatus = null) {
  const [match, setMatch] = useState(null)
  const [balls, setBalls] = useState([])
  const [scorecard, setScorecard] = useState(null)
  const [leaderboard, setLeaderboard] = useState([])
  const [chatMessages, setChatMessages] = useState([])
  const [inningsSummaries, setInningsSummaries] = useState({})
  const [connectionStatus, setConnectionStatus] = useState('connecting')
  const [isUsingCache, setIsUsingCache] = useState(false)
  const [lastSeq, setLastSeq] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const matchRef = useRef(null)
  const lastSeqRef = useRef(0)
  const pendingCommentaryRef = useRef(new Map())
  const wsRef = useRef(null)
  const pingTimerRef = useRef(null)
  const reconnectTimerRef = useRef(null)
  const retryAttemptRef = useRef(0)
  const disposedRef = useRef(false)

  useEffect(() => {
    matchRef.current = match
  }, [match])

  // Persist scorecard + last 12 balls for offline PWA viewing.
  useEffect(() => {
    if (!matchId || (!scorecard && balls.length === 0)) return
    writeOfflineCache(matchId, {
      match: matchRef.current,
      scorecard,
      balls,
    })
  }, [matchId, match, scorecard, balls])

  const syncLastSeq = useCallback(
    (seq) => {
      const safe = Number.isFinite(seq) && seq >= 0 ? Math.trunc(seq) : 0
      lastSeqRef.current = safe
      writeStoredSeq(matchId, safe)
      setLastSeq(safe)
    },
    [matchId],
  )

  const refreshMatchSummary = useCallback(async () => {
    if (!matchId) return
    try {
      const matches = await getMatches()
      if (disposedRef.current) return
      const found = Array.isArray(matches) ? matches.find((m) => m.id === matchId) : null
      if (found) {
        setMatch(found)
        setScorecard(found.scorecard ?? null)
      }
    } catch {
      // Non-fatal background refresh.
    }
  }, [matchId])

  useEffect(() => {
    if (!matchId) {
      setLoading(false)
      setConnectionStatus('offline')
      return undefined
    }

    disposedRef.current = false
    retryAttemptRef.current = 0
    pendingCommentaryRef.current = new Map()
    setMatch(null)
    setBalls([])
    setScorecard(null)
    setLeaderboard([])
    setChatMessages([])
    setInningsSummaries({})
    setIsUsingCache(false)
    setLoading(true)
    setError(null)
    setConnectionStatus(
      matchStatus === 'completed'
        ? 'completed'
        : navigator.onLine
          ? 'connecting'
          : 'offline',
    )

    const clearReconnectTimer = () => {
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current)
        reconnectTimerRef.current = null
      }
    }

    const clearPingTimer = () => {
      if (pingTimerRef.current !== null) {
        window.clearInterval(pingTimerRef.current)
        pingTimerRef.current = null
      }
    }

    const startPingTimer = (socket) => {
      clearPingTimer()
      pingTimerRef.current = window.setInterval(() => {
        if (wsRef.current === socket && socket.readyState === WebSocket.OPEN) {
          try {
            socket.send(JSON.stringify({ type: 'ping' }))
          } catch {
            // onclose will trigger reconnect if connection died.
          }
        }
      }, WS_PING_INTERVAL_MS)
    }

    const closeSocket = () => {
      clearPingTimer()
      const socket = wsRef.current
      wsRef.current = null
      if (socket) {
        socket.onopen = null
        socket.onmessage = null
        socket.onerror = null
        socket.onclose = null
        if (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING) {
          socket.close()
        }
      }
    }

    const handleSocketMessage = (event) => {
      let msg
      try {
        msg = JSON.parse(event.data)
      } catch {
        return
      }
      if (!msg || typeof msg !== 'object') return

      switch (msg.type) {
        case 'ball': {
          const seq = Number(msg.seq)
          if (!Number.isFinite(seq)) return

          // Handle demo match looping cleanly back to seq 1.
          if (seq === 1 && lastSeqRef.current > 1) {
            pendingCommentaryRef.current.clear()
            setInningsSummaries({})
            setBalls(mergeBallsSorted([], [msg], pendingCommentaryRef.current))
            syncLastSeq(1)
          } else {
            setBalls((prev) => mergeBallsSorted(prev, [msg], pendingCommentaryRef.current))
            if (seq > lastSeqRef.current) {
              syncLastSeq(seq)
            }
          }

          if (msg.scorecard) {
            setScorecard(msg.scorecard)
          } else {
            void refreshMatchSummary()
          }
          break
        }

        case 'commentary': {
          const seq = Number(msg.seq)
          const text = msg.commentary
          if (!Number.isFinite(seq) || typeof text !== 'string') return

          setBalls((prev) => {
            const idx = prev.findIndex((b) => Number(b.seq) === seq)
            if (idx === -1) {
              pendingCommentaryRef.current.set(seq, text)
              return prev
            }
            const next = prev.slice()
            next[idx] = { ...next[idx], commentary: text }
            return next
          })
          break
        }

        case 'leaderboard': {
          if (Array.isArray(msg.leaderboard)) {
            setLeaderboard(msg.leaderboard)
          }
          break
        }

        case 'chat': {
          const incoming = msg.message
          if (!incoming || !incoming.id) return
          setChatMessages((prev) => {
            if (prev.some((m) => m.id === incoming.id)) return prev
            return [...prev, incoming]
          })
          break
        }

        case 'innings_summary': {
          const inningsNum = Number(msg.innings)
          if (!Number.isFinite(inningsNum) || !Array.isArray(msg.highlights)) return
          setInningsSummaries((prev) => ({
            ...prev,
            [String(inningsNum)]: msg.highlights.slice(0, 3),
          }))
          break
        }

        default:
          break
      }
    }

    const scheduleReconnect = () => {
      if (disposedRef.current) return
      clearReconnectTimer()

      if (!navigator.onLine) {
        setConnectionStatus('offline')
        return
      }

      setConnectionStatus('reconnecting')
      const delay = Math.min(MAX_BACKOFF_MS, MIN_BACKOFF_MS * 2 ** retryAttemptRef.current)
      retryAttemptRef.current += 1

      reconnectTimerRef.current = window.setTimeout(() => {
        reconnectTimerRef.current = null
        connectSocket()
      }, delay)
    }

    const connectSocket = () => {
      if (disposedRef.current) return
      clearReconnectTimer()
      closeSocket()

      if (!navigator.onLine) {
        setConnectionStatus('offline')
        return
      }

      const url = buildWsUrl(matchId, lastSeqRef.current)
      let socket
      try {
        socket = new WebSocket(url)
      } catch {
        scheduleReconnect()
        return
      }

      wsRef.current = socket

      socket.onopen = () => {
        if (disposedRef.current || wsRef.current !== socket) return
        retryAttemptRef.current = 0
        setIsUsingCache(false)
        setConnectionStatus('live')
        startPingTimer(socket)
      }

      socket.onmessage = (event) => {
        if (disposedRef.current || wsRef.current !== socket) return
        handleSocketMessage(event)
      }

      socket.onerror = () => {
        // onclose always follows and handles reconnection.
      }

      socket.onclose = () => {
        if (disposedRef.current || wsRef.current !== socket) return
        clearPingTimer()
        wsRef.current = null
        scheduleReconnect()
      }
    }

    const handleOnline = () => {
      if (disposedRef.current) return
      retryAttemptRef.current = 0
      setConnectionStatus('reconnecting')
      connectSocket()
    }

    const handleOffline = () => {
      if (disposedRef.current) return
      clearReconnectTimer()
      setConnectionStatus('offline')
    }

    window.addEventListener('online', handleOnline)
    window.addEventListener('offline', handleOffline)

    const applyOfflineCacheFallback = (cached) => {
      if (!cached) return false
      const cachedBalls = mergeBallsSorted([], cached.balls, pendingCommentaryRef.current)
      setMatch(cached.match)
      setScorecard(cached.scorecard)
      setBalls(cachedBalls)
      setIsUsingCache(true)
      setConnectionStatus('offline')
      setError(null)
      const maxCachedSeq = cachedBalls.length > 0 ? cachedBalls[cachedBalls.length - 1].seq : 0
      syncLastSeq(maxCachedSeq)
      return true
    }

    const hydrateAndConnect = async () => {
      const savedSeq = readStoredSeq(matchId)
      const cached = readOfflineCache(matchId)

      if (!navigator.onLine && cached) {
        applyOfflineCacheFallback(cached)
        setLoading(false)
        return
      }

      let resolvedCompleted = matchStatus === 'completed'
      try {
        const [matchesRes, ballsRes, leaderboardRes, chatRes] = await Promise.all([
          getMatches(),
          getBalls(matchId, 0),
          getLeaderboard(matchId),
          getChatHistory(matchId),
        ])
        if (disposedRef.current) return

        const foundMatch = Array.isArray(matchesRes)
          ? matchesRes.find((m) => m.id === matchId) ?? null
          : null
        if (!foundMatch) {
          setError(`Match "${matchId}" was not found.`)
        }
        resolvedCompleted = resolvedCompleted || foundMatch?.status === 'completed'
        setMatch(foundMatch)
        setScorecard(foundMatch?.scorecard ?? null)
        setIsUsingCache(false)
        setInningsSummaries(
          foundMatch?.innings_summaries && typeof foundMatch.innings_summaries === 'object'
            ? foundMatch.innings_summaries
            : {},
        )

        const initialBalls = mergeBallsSorted(
          [],
          Array.isArray(ballsRes?.balls) ? ballsRes.balls : [],
          pendingCommentaryRef.current,
        )
        setBalls(initialBalls)

        const serverMaxSeq = initialBalls.length > 0 ? initialBalls[initialBalls.length - 1].seq : 0
        // Sync to server's max seq so resets/loops back to 0 or 1 clear stale stored seqs cleanly.
        if (savedSeq > serverMaxSeq) {
          pendingCommentaryRef.current.clear()
        }
        syncLastSeq(serverMaxSeq)

        setLeaderboard(Array.isArray(leaderboardRes) ? leaderboardRes : [])
        setChatMessages(Array.isArray(chatRes) ? chatRes : [])
        setError(foundMatch ? null : `Match "${matchId}" was not found.`)
        if (resolvedCompleted) {
          setConnectionStatus('completed')
        }
      } catch (err) {
        if (disposedRef.current) return
        if (applyOfflineCacheFallback(cached)) {
          return
        }
        setError(err?.message || 'Failed to load match data.')
        syncLastSeq(savedSeq)
      } finally {
        if (!disposedRef.current) {
          setLoading(false)
          if (!resolvedCompleted && navigator.onLine) {
            connectSocket()
          }
        }
      }
    }

    void hydrateAndConnect()

    return () => {
      disposedRef.current = true
      clearReconnectTimer()
      closeSocket()
      window.removeEventListener('online', handleOnline)
      window.removeEventListener('offline', handleOffline)
    }
  }, [matchId, matchStatus, refreshMatchSummary, syncLastSeq])

  return {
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
    lastSeq,
    refreshMatchSummary,
  }
}
