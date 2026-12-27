const TOKEN_KEY = 'krikbuzz_token'
const USER_KEY = 'krikbuzz_user'

const API_BASE_URL = (
  import.meta.env?.VITE_API_URL ||
  import.meta.env?.VITE_API_BASE_URL ||
  ''
).replace(/\/+$/, '')

/**
 * Structured error thrown for all non-2xx API responses and network failures.
 */
export class ApiError extends Error {
  /**
   * @param {number} status HTTP status code (0 for network errors)
   * @param {string} message Human-readable error message
   * @param {number | null} [retryAfter] Optional Retry-After value in seconds
   */
  constructor(status, message, retryAfter = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.retryAfter = retryAfter
  }
}

/** @returns {string | null} */
export function getToken() {
  try {
    return window.localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

/**
 * Persist JWT token and user profile in localStorage.
 * @param {string} token
 * @param {{ id: string, email: string, name: string, role: 'fan' | 'admin' }} user
 */
export function setSession(token, user) {
  try {
    if (token) {
      window.localStorage.setItem(TOKEN_KEY, token)
    }
    if (user) {
      window.localStorage.setItem(USER_KEY, JSON.stringify(user))
    }
  } catch {
    // Ignore storage quota/privacy errors.
  }
}

export function clearSession() {
  try {
    window.localStorage.removeItem(TOKEN_KEY)
    window.localStorage.removeItem(USER_KEY)
  } catch {
    // Ignore storage errors.
  }
}

/** @returns {{ id: string, email: string, name: string, role: 'fan' | 'admin' } | null} */
export function getSavedUser() {
  try {
    const raw = window.localStorage.getItem(USER_KEY)
    if (!raw) return null
    return JSON.parse(raw)
  } catch {
    return null
  }
}

/**
 * Parse FastAPI error detail (string or validation error array).
 * @param {any} data
 * @param {string} fallback
 * @returns {string}
 */
function extractErrorMessage(data, fallback) {
  if (!data) return fallback
  if (typeof data.detail === 'string' && data.detail.trim()) {
    return data.detail
  }
  if (Array.isArray(data.detail) && data.detail.length > 0) {
    const first = data.detail[0]
    if (first && typeof first.msg === 'string') {
      return first.msg
    }
  }
  if (typeof data.message === 'string' && data.message.trim()) {
    return data.message
  }
  return fallback
}

/**
 * @param {string} path
 * @param {{ method?: string, body?: any, auth?: boolean, headers?: Record<string, string> }} [options]
 */
async function request(path, { method = 'GET', body, auth = false, headers = {} } = {}) {
  const reqHeaders = { Accept: 'application/json', ...headers }

  if (body !== undefined) {
    reqHeaders['Content-Type'] = 'application/json'
  }

  if (auth) {
    const token = getToken()
    if (token) {
      reqHeaders.Authorization = `Bearer ${token}`
    }
  }

  let response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers: reqHeaders,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError(0, 'Network error. Please check your connection and try again.')
  }

  const contentType = response.headers.get('content-type') || ''
  const isJson = contentType.includes('application/json')
  const data = isJson ? await response.json().catch(() => null) : null

  if (!response.ok) {
    const retryHeader = response.headers.get('retry-after')
    const parsedRetry = retryHeader !== null ? Number.parseFloat(retryHeader) : Number.NaN
    const retryAfter = Number.isFinite(parsedRetry) ? parsedRetry : null
    const message = extractErrorMessage(data, `Request failed with status ${response.status}`)
    throw new ApiError(response.status, message, retryAfter)
  }

  return data
}

/**
 * @param {{ email: string, password: string, name: string }} payload
 */
export async function signup(payload) {
  const data = await request('/api/auth/signup', {
    method: 'POST',
    body: payload,
  })
  if (data?.token && data?.user) {
    setSession(data.token, data.user)
  }
  return data
}

/**
 * @param {{ email: string, password: string }} payload
 */
export async function login(payload) {
  const data = await request('/api/auth/login', {
    method: 'POST',
    body: payload,
  })
  if (data?.token && data?.user) {
    setSession(data.token, data.user)
  }
  return data
}

/**
 * Fetch all matches with their live scorecard.
 */
export async function getMatches() {
  return request('/api/matches')
}

/**
 * Fetch deliveries strictly after `since` ordered by seq ASC.
 * @param {string} matchId
 * @param {number} [since=0]
 */
export async function getBalls(matchId, since = 0) {
  const safeSince = Number.isFinite(since) ? Math.max(0, Math.trunc(since)) : 0
  return request(`/api/matches/${encodeURIComponent(matchId)}/balls?since=${safeSince}`)
}

/**
 * Submit an over runs-bucket prediction (`0-5` | `6-10` | `11+`).
 * @param {string} matchId
 * @param {{ innings: number, over: number, bucket: '0-5' | '6-10' | '11+' }} payload
 */
export async function submitPrediction(matchId, payload) {
  return request(`/api/matches/${encodeURIComponent(matchId)}/predictions`, {
    method: 'POST',
    body: payload,
    auth: true,
  })
}

/**
 * Fetch the signed-in user's predictions and awarded points for a match.
 * @param {string} matchId
 */
export async function getMyPredictions(matchId) {
  return request(`/api/matches/${encodeURIComponent(matchId)}/predictions/me`, {
    auth: true,
  })
}

/**
 * Fetch the sorted prediction leaderboard for a match.
 * @param {string} matchId
 */
export async function getLeaderboard(matchId) {
  return request(`/api/matches/${encodeURIComponent(matchId)}/leaderboard`)
}

/**
 * Fetch latest chat history ordered oldest-to-newest.
 * @param {string} matchId
 * @param {number} [limit=50]
 */
export async function getChatHistory(matchId, limit = 50) {
  const safeLimit = Number.isFinite(limit) ? Math.min(200, Math.max(1, Math.trunc(limit))) : 50
  return request(`/api/matches/${encodeURIComponent(matchId)}/chat?limit=${safeLimit}`)
}

/**
 * Send a moderated, rate-limited fan chat message.
 * @param {string} matchId
 * @param {string} text
 */
export async function sendChat(matchId, text) {
  return request(`/api/matches/${encodeURIComponent(matchId)}/chat`, {
    method: 'POST',
    body: { text },
    auth: true,
  })
}

/**
 * Ask a grounded question about the match.
 * @param {string} matchId
 * @param {string} question
 */
export async function askMatch(matchId, question) {
  return request(`/api/matches/${encodeURIComponent(matchId)}/ask`, {
    method: 'POST',
    body: { question },
  })
}

/**
 * Admin-only: trigger the next simulated delivery (optionally with custom overrides).
 * @param {string} matchId
 * @param {Record<string, any> | undefined} [customBall]
 */
export async function triggerSimulate(matchId, customBall = undefined) {
  return request(`/api/matches/${encodeURIComponent(matchId)}/simulate`, {
    method: 'POST',
    body: customBall,
    auth: true,
  })
}
