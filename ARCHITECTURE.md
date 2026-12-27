# Krikbuzz Live — Architecture

This document describes the system architecture, data model, real-time streaming guarantees, AI grounding pipeline, frontend structure, deployment topology, and scaling plan for **Krikbuzz Live**.

---

## 1. System Overview

Krikbuzz Live is a real-time, mobile-first international T20I cricket match centre built as a monorepo with a **FastAPI** backend and a **React + Vite + Tailwind CSS v4** Progressive Web App (PWA) frontend. In production, a single multi-stage Docker container serves both the built SPA/PWA assets and the FastAPI REST + WebSocket API on one origin.

```mermaid
flowchart LR
    Client["React PWA Client\n(SPA, SW, localStorage cache)"]
    Edge["Reverse Proxy / Platform\n(Render / Northflank / Railway)"]
    API["FastAPI Instance\n(REST API, /ws Hub, Static SPA)"]
    Sim["MatchSimulator Loops\n(demo: 2.8s | eng-aus-live: 12-20s)"]
    Hook["on_ball_persisted Hook\n(Broadcast first, async work after)"]
    DB[("PostgreSQL (asyncpg)\nNeon / Self-hosted")]
    Redis[("Redis Pub/Sub (optional, G1)\nUpstash TLS rediss://")]
    AI["LLM Provider (httpx)\nGemini / Groq / OpenRouter / OpenAI"]

    Client -- "HTTPS /api/* & static assets" --> Edge
    Client <-- "WSS /ws?matchId=...&since=seq" --> Edge
    Edge --> API
    Sim -- "create_next_ball()" --> DB
    Sim -- "on_ball_saved()" --> Hook
    API -- "REST reads/writes" --> DB
    API -- "POST /simulate" --> Hook
    Hook -- "publish()" --> Redis
    Redis -. "pmessage -> dispatch_local()" .-> API
    Hook -. "asyncio.create_task (non-blocking)" .-> AI
    AI -- "commentary / innings_summaries" --> DB
    AI -. "broadcast_event()" .-> Redis
    API -- "moderate_chat / ask" --> AI
```

> **Single-instance fallback:** When `REDIS_URL` is unset, `MatchEventBus` skips Redis and calls `ws_manager.dispatch_local()` directly in memory.

---

## 2. Repository Structure

```text
krikbuzz-live/
├── Dockerfile                   # Multi-stage build (node:20-alpine -> python:3.11-slim)
├── .dockerignore
├── .env.example
├── spec.md                      # Functional & API contract specification
├── README.md                    # Setup, testing, and quickstart guide
├── ARCHITECTURE.md              # This document
├── backend/
│   ├── requirements.txt
│   ├── pyproject.toml           # pytest-asyncio configuration
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, lifespan, SPA/PWA static mount
│   │   ├── seed.py              # Idempotent seed: 2 live matches, 2 verified Dec 2026 finals, admin user
│   │   ├── core/
│   │   │   ├── config.py        # Pydantic Settings loaded from root .env / env vars
│   │   │   └── security.py      # bcrypt password hashing & PyJWT bearer tokens
│   │   ├── db/
│   │   │   ├── base.py          # SQLAlchemy DeclarativeBase
│   │   │   ├── session.py       # URL normalization (asyncpg + Neon SSL), engine, additive Match migrations
│   │   │   └── seed.py          # Re-exports app.seed
│   │   ├── models/              # User, Match, Ball, Prediction, ChatMessage
│   │   ├── schemas/             # Pydantic request/response schemas (auth, prediction)
│   │   ├── api/
│   │   │   ├── deps.py          # get_current_user, require_role, require_fan, require_admin
│   │   │   └── routes/          # health.py (/api/health), auth.py (/api/auth/*)
│   │   ├── routers/             # matches.py, predictions.py, chat.py, ask.py, ws.py
│   │   └── services/
│   │       ├── cricket_engine.py  # Pure-Python scorecard calculator (no DB/FastAPI imports)
│   │       ├── simulator.py       # Delivery generator, locked seq allocator, MatchSimulator loops
│   │       ├── scoring.py         # Bucket mapping, points calculation, over-lock & leaderboard queries
│   │       ├── ws_manager.py      # ClientSession rooms & bounded asyncio.Queue fan-out
│   │       ├── pubsub.py          # MatchEventBus (Redis Pub/Sub + TLS + auto-reconnect)
│   │       ├── rate_limiter.py    # SlidingWindowRateLimiter (5 chat msgs / 10s per user)
│   │       ├── ai_service.py      # Grounded snapshot builder, moderation, commentary, Q&A, innings summary
│   │       └── events.py          # Shared on_ball_persisted hook & non-blocking background tasks
│   └── tests/                   # Auth, cricket, WS 50-client load, predictions, AI, G1, G2, pacing, deploy, contract
└── frontend/
    ├── index.html               # Plus Jakarta Sans font, PWA manifest, theme-color
    ├── vite.config.js           # Dev proxy: /api -> 127.0.0.1:8000, /ws -> ws://127.0.0.1:8000
    ├── public/                  # icon.svg, manifest.webmanifest, sw.js (krikbuzz-live-v2)
    └── src/
        ├── main.jsx             # React root + production-only Service Worker registration
        ├── index.css            # Night-Stadium Navy + Emerald Mint design tokens & utility classes
        ├── App.jsx              # History API routing (/ and /match/:id), MatchCentre shell
        ├── api/client.js        # Same-origin REST client, ApiError, localStorage auth helpers
        ├── hooks/
        │   └── useMatchSocket.js  # REST hydration, WS replay, 25s ping keepalive, offline cache
        └── components/
            ├── TopBar.jsx           # Italic Krikbuzz wordmark, Login/User pill, admin Bowl button
            ├── BottomNav.jsx        # Mobile floating white rounded 4-tab dock
            ├── HomePage.jsx         # Match Centre landing page with All / Live / Completed filters
            ├── MatchCard.jsx        # Live (emerald accent) & completed match summary cards
            ├── CountryBadge.jsx     # Offline-safe inline SVG flags (IND, AUS, ENG, SL, SA)
            ├── Scoreboard.jsx       # Stadium-navy glass header, dual final boxes / live score & 6-ball strip
            ├── BallFeed.jsx         # Live commentary feed, innings summary highlights, final scorecard tables
            ├── PredictionsPanel.jsx # Over bucket picker, /predictions/me history, live leaderboard
            ├── ChatPanel.jsx        # Moderated real-time fan chat room (422 & 429 inline feedback)
            ├── AskMatchPanel.jsx    # Grounded Q&A with starter chips, Web Speech mic & TTS read aloud
            └── AuthModal.jsx        # Login / Sign Up accessible modal dialog
```

---

## 3. Data Model

```mermaid
erDiagram
    USERS ||--o{ PREDICTIONS : submits
    USERS ||--o{ CHAT_MESSAGES : sends
    MATCHES ||--o{ BALLS : contains
    MATCHES ||--o{ PREDICTIONS : tracks
    MATCHES ||--o{ CHAT_MESSAGES : hosts

    USERS {
        string id PK
        string email UK
        string password_hash
        string name
        string role "fan | admin"
        datetime created_at
    }
    MATCHES {
        string id PK
        string title
        string team_a
        string team_b
        string team_a_code
        string team_b_code
        string series_name
        string venue
        string match_date "nullable"
        string result_summary "nullable"
        json final_scorecard "nullable (verified finals)"
        json innings_summaries "nullable (top 3 bullets per innings)"
        int overs_per_innings
        string status "upcoming | live | completed"
        int current_innings
        bool is_demo
        datetime created_at
    }
    BALLS {
        int id PK
        string match_id FK
        int seq "UNIQUE(match_id, seq)"
        int innings
        int over "1-indexed"
        int ball_in_over
        string batter
        string bowler
        int runs_bat
        int extras
        string extra_type "nullable"
        bool is_legal
        bool is_wicket
        string wicket_kind "nullable"
        string commentary "nullable"
        datetime created_at
    }
    PREDICTIONS {
        string id PK
        string match_id FK
        string user_id FK
        int innings
        int over
        string bucket "0-5 | 6-10 | 11+"
        int points "nullable until over scored"
        datetime created_at
    }
    CHAT_MESSAGES {
        string id PK
        string match_id FK
        string user_id FK
        string text
        datetime created_at
    }
```

### Key Integrity Constraints & Migrations
- `balls`: `UNIQUE(match_id, seq)` enforces strict monotonic delivery ordering per match.
- `predictions`: `UNIQUE(match_id, user_id, innings, over)` prevents duplicate predictions for the same over, plus `CHECK` constraints on `bucket` and `innings`.
- `users`: `CHECK` constraint enforcing `role IN ('fan', 'admin')`.
- **Database initialization:** `init_db()` in `backend/app/db/session.py` creates missing tables and runs additive `ALTER TABLE` migrations (`_ensure_match_columns`) for Match metadata (`team_a_code`, `team_b_code`, `series_name`, `venue`, `match_date`, `result_summary`, `final_scorecard`, `innings_summaries`).
- **Cloud URL normalization:** `normalize_database_url()` rewrites `postgres://` and `postgresql://` to `postgresql+asyncpg://`, maps Neon `sslmode=require` / `ssl=require` to `connect_args={"ssl": True}`, strips incompatible libpq `channel_binding` query params, and configures `pool_pre_ping=True` and `pool_recycle=300`.

### Seeded Fixtures (`backend/app/seed.py`)
- **Live simulators (international T20Is only):**
  - `demo` (`India vs Australia`, Wankhede Stadium, Mumbai) — loops forever with `2.8s` elapsed-time-compensated cadence and AI commentary enabled.
  - `eng-aus-live` (`England vs Australia`, MCG, Melbourne) — loops independently with variable `12.0–20.0s` delays plus an extra `8.0–12.0s` break after wickets or the 6th legal ball of an over (uses fast deterministic commentary).
- **Verified completed Dec 2026 results (zero synthetic balls):**
  - `ind-sl-2nd-t20i-2026` (`India vs Sri Lanka`, 24 Dec 2026, Barabati Stadium, Cuttack) — stores verified `final_scorecard` and grounded `innings_summaries`.
  - `aus-eng-5th-t20i-2026` (`Australia vs England`, 2 Dec 2026, Manuka Oval, Canberra) — stores verified `final_scorecard` and grounded `innings_summaries`.

---

## 4. API & WebSocket Contract

### REST Endpoints (`/api/*`)

| Method & Path | Auth | Purpose |
| --- | --- | --- |
| `GET /api/health` | Public | Liveness check (`{"status": "ok"}`) |
| `POST /api/auth/signup` | Public | Register fan account (`role` always forced to `"fan"`), returns `{token, user}` |
| `POST /api/auth/login` | Public | Verify credentials, return `{token, user}` |
| `GET /api/auth/me` | Bearer | Return authenticated user profile |
| `GET /api/matches` | Public | Matches sorted `demo` → other `live` → `upcoming` → `completed`, with `scorecard` (`final_scorecard` for completed matches) and `innings_summaries` |
| `GET /api/matches/{match_id}/balls?since=0` | Public | Deliveries strictly after `seq=since`, ordered `seq ASC` |
| `POST /api/matches/{match_id}/simulate` | Admin (`403` for fan) | Persist next random or custom delivery and invoke `on_ball_persisted` |
| `POST /api/matches/{match_id}/predictions` | Bearer | Submit `{innings, over, bucket}`; `400` if completed/out-of-range, `409` if over started or duplicate |
| `GET /api/matches/{match_id}/predictions/me` | Bearer | Return signed-in user's predictions and awarded points for the match |
| `GET /api/matches/{match_id}/leaderboard` | Public | Scored predictions summed per user (`points DESC, user_id ASC`) |
| `GET /api/matches/{match_id}/chat?limit=50` | Public | Recent fan chat messages ordered oldest-to-newest |
| `POST /api/matches/{match_id}/chat` | Bearer | Rate-limited (`429`, 5 msgs / 10s) and AI-moderated (`422` if abusive); persists & broadcasts |
| `POST /api/matches/{match_id}/ask` | Public | Grounded Q&A over deterministic match snapshot or `final_scorecard` |

### WebSocket Endpoint (`/ws?matchId=<id>&since=<seq>`)

Server-to-client JSON event types:
- `ball`: `{"type": "ball", "seq": <int>, ..., "scorecard": {...}}`
- `commentary`: `{"type": "commentary", "match_id": "...", "seq": <int>, "commentary": "..."}`
- `leaderboard`: `{"type": "leaderboard", "match_id": "...", "innings": <int>, "over": <int>, "leaderboard": [...]}`
- `chat`: `{"type": "chat", "match_id": "...", "message": {...}}`
- `innings_summary`: `{"type": "innings_summary", "match_id": "...", "innings": <int>, "highlights": ["...", "...", "..."]}`
- `pong`: response to client keepalive `{"type": "ping"}` (sent every `25s`).

---

## 5. Core Workflows

### 5.1 Gap-Free, Duplicate-Free Delivery & Reconnect Replay

```mermaid
sequenceDiagram
    participant Client as Browser (useMatchSocket)
    participant WS as /ws Handler
    participant Bus as MatchEventBus (Redis / Local)
    participant DB as PostgreSQL

    Client->>WS: Connect /ws?matchId=demo&since=10
    WS->>WS: ws_manager.register(last_sent_seq=10, is_replaying=True)
    Note over Bus,WS: Live ball seq=13 arrives during DB read -> buffered in session.queue
    WS->>DB: SELECT balls WHERE match_id='demo' AND seq > 10 ORDER BY seq ASC
    DB-->>WS: seq 11, 12, 13
    WS-->>Client: Send seq 11, 12, 13 (last_sent_seq=13)
    Note over WS: Release DB session immediately (idle sockets hold no DB connection)
    WS->>WS: Drain session.queue (skip ball seq <= 13)
    WS-->>Client: Stream seq 14, 15, ...
    Client->>Client: Deduplicate by seq, sort ASC, persist lastSeq to localStorage
```

- **Sequence allocation:** `create_next_ball()` acquires a row lock (`SELECT ... FOR UPDATE`) on `Match` and retries up to 5 times on `IntegrityError`, guaranteeing strictly monotonic `seq` values.
- **Slow-client isolation:** Each `ClientSession` holds a bounded `asyncio.Queue(maxsize=512)`; broadcasts use `put_nowait`, dropping the oldest event for a stalled client rather than blocking other spectators.
- **Demo loop handling:** When `demo` completes and restarts at `seq = 1`, the client clears prior balls and `innings_summaries` cleanly, and `Match.innings_summaries` is reset on the server.

### 5.2 Non-Blocking Post-Persistence Pipeline (`on_ball_persisted`)

1. Broadcast the `"ball"` payload (with updated `scorecard`) immediately via `ws_manager.broadcast_ball(...)` so live score updates stay sub-second.
2. Fire-and-forget `asyncio.create_task` for single-ball commentary (`generate_and_broadcast_commentary`), opening its own DB session to persist `Ball.commentary` and emit `"commentary"`.
3. If the delivery completed an innings (10th wicket or final legal ball), fire-and-forget `generate_and_broadcast_innings_summary` to generate 3 grounded highlights, persist them to `Match.innings_summaries` (and in-memory cache), and emit `"innings_summary"`.
4. If the over is complete (6 legal balls, 10th wicket in the over, or mid-over Innings 2 run chase), score all unscored predictions (`points IS NULL`) idempotently, commit, and broadcast `"leaderboard"`.

### 5.3 Multi-Instance Scaling via Redis Pub/Sub (G1)

- When `REDIS_URL` is configured (supports `redis://` and Upstash TLS `rediss://`), `MatchEventBus` publishes JSON events strictly to channel `krikbuzz:match:{match_id}` without calling `dispatch_local` locally — avoiding double-delivery.
- Every server instance subscribes to `krikbuzz:match:*` with `health_check_interval=30`, `retry_on_timeout=True`, and an exponential-backoff reconnect loop (`1s → 10s`), forwarding incoming `pmessage` payloads to `ws_manager.dispatch_local()`.
- Secondary replicas run with `DISABLE_SIMULATOR=1` so only a single instance drives the background `MatchSimulator` loops.

### 5.4 Grounded AI & Anti-Hallucination Controls

- **Single-delivery commentary:** LLM sees only one ball's JSON (no cumulative scores or prior history). On timeout/failure/`429`, a 60-second cooldown (`_commentary_backoff_until`) engages and deterministic template commentary is used.
- **Chat moderation:** Fast local regex filter checks obvious abuse/slurs first, followed by LLM strict-JSON classification (`{"allowed": bool, "reason": "..."}`). Blocked messages return HTTP `422` and are never persisted.
- **Ask the Match (`/ask`):**
  - Live matches pass `build_match_stats_snapshot()` computed deterministically by `cricket_engine.compute_scorecard()`.
  - Verified completed matches pass `final_scorecard` and match metadata directly.
  - LLM runs at `temperature=0.0` with a strict refusal prompt (`"I don't have enough data from this match to answer that."`).
  - If the LLM is unavailable or rate-limited (`429`), `_fallback_answer_from_snapshot()` answers supported factual questions (top scorer, best bowling, last-over runs, score, result, Player of the Match, venue/date) strictly from stored JSON, while still refusing out-of-scope questions (weather, pitch, toss, crowd, umpire).
- **Innings summaries:** Strict JSON mode requesting exactly 3 bullets from the completed innings snapshot, with a deterministic 3-bullet fallback on failure.

---

## 6. Frontend Architecture

- **Theme & layout:** Night-Stadium Navy (`.stadium-header`) + Emerald Mint (`#0A5C40` / `#34D399` / `#DFF6EC`) + crisp white rounded cards (`.kb-card`, `.kb-card-accent`) on `#EDF2F7` canvas, using **Plus Jakarta Sans** and `tabular-nums` for scores.
- **Routing:** Lightweight History API routing in `App.jsx` (`/` → `HomePage`, `/match/:id` → `MatchCentre`). Completed matches display verified dual innings scores and skip opening a WebSocket.
- **Offline PWA:** `manifest.webmanifest` and `sw.js` (`krikbuzz-live-v2`) register **only in production builds** (`import.meta.env.PROD`; dev mode unregisters stale workers to avoid caching Vite modules). `useMatchSocket` saves each match's latest `scorecard` and last 12 balls to `localStorage` under `krikbuzz_offline_cache_${matchId}` for offline viewing.
- **Voice Q&A:** `AskMatchPanel` integrates Web Speech API (`SpeechRecognition` / `webkitSpeechRecognition`) for hands-free voice questions and optional `window.speechSynthesis` read-aloud output.
- **Over numbering convention:** Internal DB `over` and `current_over` are **1-indexed** (`1..20`) for locking and `"Predict Over X Runs"`, while delivery badges use **completed-over cricket notation** (`(over - 1).ball_in_over`, e.g., `0.1`, `15.3`).

---

## 7. Production Deployment Topology

- **Single-URL Docker container (`Dockerfile`):**
  1. Stage 1 (`node:20-alpine`): installs frontend dependencies (`npm ci`) and builds `frontend/dist`.
  2. Stage 2 (`python:3.11-slim`): installs `backend/requirements.txt`, copies `backend/` into `/app`, copies `frontend/dist` into `/app/static`, and starts:
     `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers`
- **SPA & PWA serving (`main.py`):** `_mount_spa()` mounts `/assets`, serves `/manifest.webmanifest`, `/sw.js`, and `/icon.svg`, and routes non-API/non-WS fallback paths to `static/index.html` with path-traversal protection.
- **Same-origin defaults:** Frontend uses relative `/api/...` and same-origin `ws|wss://<host>/ws` when `VITE_API_URL` / `VITE_WS_URL` are unset.
- **Worker constraint:** Always run **1 worker per container** so in-memory `MatchSimulator` loops do not duplicate deliveries; scale horizontally by adding containers with `REDIS_URL` set and `DISABLE_SIMULATOR=1` on secondary replicas.

---

## 8. Scaling to 100,000 Concurrent Fans

1. **WebSocket fan-out (breaks first):** A single uvicorn process hits OS file-descriptor limits, per-socket memory overhead, and repeated `send_json` serialization cost. Scale via a fleet of stateless WS gateway replicas behind a load balancer, pre-serialize ball payloads once to UTF-8 JSON bytes per node, and fan out over Redis Pub/Sub / Streams or a dedicated edge broker (e.g., Centrifugo / NATS).
2. **Reconnect storms on PostgreSQL:** Simultaneous `?since=<seq>` replays after a wicket or network blip can saturate DB pools. Serve recent ball history from a Redis ring buffer / sorted set (`ZRANGEBYSCORE`), place PgBouncer in transaction-pooling mode for writes, and route cold reads to replicas.
3. **Shared rate limiting:** Move `SlidingWindowRateLimiter` from process memory to Redis (`ZSET` / Lua script) so limits stay consistent across replicas.
4. **LLM quota & latency protection:** Keep commentary strictly once-per-ball (never per viewer), cache normalized `/ask` responses keyed by `(match_id, last_seq, question)`, add per-user `/ask` quotas, and offload async AI jobs to a dedicated worker queue.
