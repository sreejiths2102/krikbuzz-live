# Krikbuzz Live

Real-time, mobile-first cricket match centre with live ball-by-ball updates, over predictions & leaderboard, moderated fan chat, grounded AI commentary/Q&A, optional Redis Pub/Sub scaling (G1), AI innings summaries (G2), Offline PWA scorecard, and Voice "Ask the Match".

See [spec.md](spec.md) for the full specification and evaluation contract.

---

## Architecture

```mermaid
flowchart LR
    Client["React + Vite + Tailwind PWA\n(Mobile-first, SW + localStorage cache)"]
    API["FastAPI Server\n(REST API + /ws WebSocket Hub)"]
    Sim["MatchSimulator\n(demo match, 1 ball / 2.5s)"]
    Hook["on_ball_persisted Hook\n(broadcast first, async tasks after)"]
    DB[("PostgreSQL\n(async SQLAlchemy + asyncpg)")]
    Redis[("Redis Pub/Sub (optional, G1)\nchannel: krikbuzz:match:<id>")]
    AI["Grounded AI Service\n(Gemini / Groq / OpenRouter)"]

    Client -- "HTTP /api/*" --> API
    Client <-- "WebSocket /ws?matchId=demo&since=seq" --> API
    Sim -- "create_next_ball()" --> DB
    Sim -- "on_ball_saved" --> Hook
    API -- "REST writes (auth, predictions, chat, simulate)" --> DB
    API -- "POST /simulate" --> Hook
    Hook -- "broadcast_ball()" --> Redis
    Redis -. "pmessage -> dispatch_local()" .-> API
    Hook -. "create_task (non-blocking)" .-> AI
    AI -- "commentary / summary" --> DB
    AI -. "broadcast_event()" .-> Redis
    API -- "moderate_chat / ask" --> AI
```

> When `REDIS_URL` is not set, `MatchEventBus` falls back cleanly to single-instance in-memory dispatch (`ws_manager.dispatch_local`).

### Repository layout

```text
krikbuzz-live/
├── .env.example                 # Required & optional environment variables
├── spec.md                      # Project specification & API contract
├── backend/
│   ├── pyproject.toml           # pytest config (asyncio_mode = "auto")
│   ├── requirements.txt         # FastAPI, SQLAlchemy[asyncio], asyncpg, redis, PyJWT, passlib/bcrypt, httpx, pytest
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, lifespan (seed, Redis bus, MatchSimulator), router mounts
│   │   ├── core/                # Settings (config.py) & bcrypt/JWT helpers (security.py)
│   │   ├── db/                  # Declarative Base, async engine/session, idempotent startup seed
│   │   ├── models/              # User, Match, Ball (unique match_id+seq), Prediction (unique user+over), ChatMessage
│   │   ├── schemas/             # Pydantic request/response schemas (auth, prediction)
│   │   ├── api/                 # Auth routes (/api/auth/*), health (/api/health), role deps (require_admin)
│   │   ├── routers/             # matches, predictions, chat, ask, ws (/ws)
│   │   └── services/            # cricket_engine, simulator, scoring, ws_manager, pubsub, rate_limiter, ai_service, events
│   └── tests/                   # Unit, load (50 WS clients), G1/G2, and full contract audit tests
└── frontend/
    ├── index.html               # Manifest link, icon, theme-color meta
    ├── vite.config.js           # Proxies /api -> 127.0.0.1:8000 and /ws -> ws://127.0.0.1:8000
    ├── public/                  # icon.svg, manifest.webmanifest, sw.js (app shell + offline API cache)
    └── src/
        ├── main.jsx             # React root + Service Worker registration
        ├── App.jsx              # Mobile-first tabbed shell / desktop 2-column grid
        ├── api/client.js        # Typed REST client + ApiError + localStorage session helpers
        ├── hooks/useMatchSocket.js  # Hydrate + WS reconnect replay + offline scorecard cache
        └── components/          # Scoreboard, AuthModal, BallFeed, PredictionsPanel, ChatPanel, AskMatchPanel
```

---

## Local Setup

### 1. Environment variables

Copy `.env.example` to `.env` in the repo root and configure values:

```powershell
Copy-Item .env.example .env   # macOS/Linux: cp .env.example .env
```

Key variables (see [.env.example](.env.example)):

| Variable | Required | Notes |
| --- | --- | --- |
| `DATABASE_URL` | Yes | Async PostgreSQL URL using `postgresql+asyncpg://...` |
| `JWT_SECRET` | Yes | Random secret (32+ bytes recommended for HS256) |
| `LLM_API_KEY` | Yes (for live AI) | Gemini (`AIza...`/`AQ....`), Groq (`gsk_...`), or OpenRouter (`sk-or-...`) |
| `LLM_PROVIDER` / `LLM_MODEL` / `LLM_BASE_URL` | Optional | Auto-detected from key prefix when omitted; Gemini defaults to `gemini-3.5-flash-lite` |
| `DISABLE_AI_COMMENTARY` | Optional | Set `1` to use deterministic commentary and save free-tier LLM quota for `/ask` and moderation |
| `DISABLE_SIMULATOR` | Optional | Set `1` to disable the background demo ball loop (used in tests and secondary instances) |
| `REDIS_URL` | Optional | Enable G1 multi-instance WebSocket Pub/Sub (e.g. `redis://localhost:6379/0`) |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` / `ADMIN_NAME` | Optional | Override default seeded admin (`admin@krikbuzz.live` / `admin12345`) |
| `CORS_ORIGINS` | Optional | Comma-separated allowed origins (default `http://localhost:5173`) |
| `VITE_API_BASE_URL` | Optional | Override API origin for deployed frontend builds (empty in dev uses Vite proxy) |

### 2. PostgreSQL

Make sure PostgreSQL is running (or launch one with Docker):

```powershell
docker run --name krikbuzz-pg -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=krikbuzz -p 5432:5432 -d postgres:16
```

> Hosted Postgres tip: use `postgresql+asyncpg://...` (not bare `postgresql://`), and replace `?sslmode=require` with `?ssl=require` for `asyncpg`.

### 3. Backend setup & run

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt   # macOS/Linux: .venv/bin/pip install -r requirements.txt
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000 # macOS/Linux: .venv/bin/uvicorn app.main:app --reload --port 8000
```

Startup automatically creates tables, seeds match `demo` (`India vs Australia`), seeds the admin user, and starts `MatchSimulator` (1 ball every 2.5s, looping forever).

- Health check: `http://localhost:8000/api/health`
- Swagger docs: `http://localhost:8000/docs`

### 4. Frontend setup & run

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` (Vite proxies `/api` and `/ws` to `127.0.0.1:8000`).

To produce a production bundle:

```powershell
cd frontend
npm run build
```

### 5. Running 2 backend instances with Redis Pub/Sub (G1)

Start Redis:

```powershell
docker run --name krikbuzz-redis -p 6379:6379 -d redis:7
```

Run two API servers sharing the same PostgreSQL and Redis (disable the simulator on instance 2 so only one loop bowls balls):

```powershell
# Terminal 1 — instance 1 (bowls the demo match)
cd backend
$env:REDIS_URL="redis://localhost:6379/0"
.\.venv\Scripts\uvicorn.exe app.main:app --port 8000

# Terminal 2 — instance 2 (receives events via Redis channel krikbuzz:match:demo)
cd backend
$env:REDIS_URL="redis://localhost:6379/0"
$env:DISABLE_SIMULATOR="1"
.\.venv\Scripts\uvicorn.exe app.main:app --port 8001
```

Connect a WebSocket client to `ws://localhost:8001/ws?matchId=demo&since=0` and trigger `POST http://localhost:8000/api/matches/demo/simulate` as admin — the ball event arrives on instance 2 in under 1 second.

---

## Running Tests

Backend tests use an isolated in-memory async SQLite DB (`StaticPool`) and mocked LLM calls where appropriate, so **no running PostgreSQL or LLM key is required**. Always run with `DISABLE_SIMULATOR=1`:

```powershell
cd backend
$env:DISABLE_SIMULATOR="1"
$env:DISABLE_AI_COMMENTARY="1"

# Full test suite (all unit, feature, load, G1/G2, and contract tests)
.\.venv\Scripts\python.exe -m pytest -v

# Individual targeted suites
.\.venv\Scripts\python.exe -m pytest tests/test_m2_cricket.py tests/test_m4_predictions.py tests/test_m5_m6_ai.py -v

# 50-client WebSocket fan-out (<1s) + concurrent reconnect replay test (M3)
.\.venv\Scripts\python.exe -m pytest tests/test_m3_ws_load.py -v -s

# Full SPEC.md contract audit end-to-end test
.\.venv\Scripts\python.exe -m pytest tests/test_contract_audit.py -v

# G1 Redis Pub/Sub tests (mocked broker by default; set TEST_REDIS_URL for live Redis)
.\.venv\Scripts\python.exe -m pytest tests/test_g1_redis_pubsub.py -v

# G2 AI innings summary (3 highlights) tests
.\.venv\Scripts\python.exe -m pytest tests/test_g2_innings_summary.py -v
```

*(On macOS/Linux replace `$env:VAR="1"` with `VAR=1` and `.\.venv\Scripts\python.exe` with `.venv/bin/python`.)*

---

## Technical Design Notes

### 1. Zero-gap, zero-duplicate reconnect replay

- **Monotonic sequencing:** Every delivery is stored with a DB-enforced unique constraint `uq_balls_match_seq` on `(match_id, seq)`. `create_next_ball` locks the parent `Match` row (`SELECT ... FOR UPDATE` on PostgreSQL) and retries on `IntegrityError` to safely allocate `max(seq) + 1`.
- **Buffer-during-replay on `/ws`:**
  1. The client persists its highest seen `lastSeq` per match in `localStorage` and reconnects with exponential backoff (`1s → 10s`) to `/ws?matchId=<id>&since=<lastSeq>`.
  2. On connect, the server calls `ws_manager.register(matchId, websocket, last_sent_seq=since)` **before** querying PostgreSQL. Because the session is already in the match room with `is_replaying=True`, any live ball broadcast during the DB read is buffered into its per-client `asyncio.Queue` immediately.
  3. Replay runs inside a short-lived DB session (`seq > since ORDER BY seq ASC`), sending every missed delivery and updating `session.last_sent_seq`. That DB connection is released immediately afterward so idle sockets hold zero pooled DB connections.
  4. The sender task then drains `session.queue`, skipping any `"ball"` message with `seq <= session.last_sent_seq` to eliminate overlap duplicates, while client-side `useMatchSocket` also deduplicates and sorts by `seq` (and cleanly resets when the looping demo match restarts at `seq = 1`).
- **Non-blocking fan-out:** Each client owns a bounded `asyncio.Queue` (default `512`). Broadcasts use `put_nowait`, so one slow client never stalls other fans.

### 2. Preventing AI hallucination in Commentary and "Ask the Match"

- **Single-delivery commentary (`generate_ball_commentary`):**
  - Sends **only** that single ball's structured JSON (`over`, `ball`, `batter`, `bowler`, `runs`, `extra_type`, `is_wicket`, `wicket_type`) — no score totals, history, or match metadata that could tempt extrapolation.
  - Runs strictly in a fire-and-forget `asyncio.create_task` **after** `ws_manager.broadcast_ball(...)`, updating `Ball.commentary` in its own DB session and emitting a `"commentary"` event. Timeouts, errors, or `429` rate limits trigger a 60-second cooldown and crisp deterministic template fallback.
- **Grounded Q&A (`answer_match_question`):**
  - `build_match_stats_snapshot(match, balls)` computes all numbers deterministically in Python via `cricket_engine.compute_scorecard(balls)` (exact score, wickets, overs, run rate, top batters sorted by runs, top bowlers sorted by wickets then economy, over-by-over runs, fall of wickets, last 6 deliveries).
  - The LLM receives **only** that snapshot JSON and the user's question at **`temperature=0.0`**, with a strict system prompt forbidding guesses, extrapolation, weather/history claims, or invented stats, and forcing refusal (`"I don't have enough data from this match to answer that."`) when data is absent.
  - Empty matches short-circuit before calling the LLM; LLM outages/`429` return a truthful temporary-unavailable notice rather than fabricating numbers.
- **Innings summaries (`generate_innings_summary`):** Strict JSON mode (`{"highlights": [3 bullets]}`) grounded only in the completed innings snapshot, with a deterministic 3-bullet fallback on failure.

### 3. What breaks first at 100,000 concurrent fans — and scaling plan

1. **Single-process WebSocket fan-out & OS limits (breaks first):**
   - One FastAPI/uvicorn process hits file-descriptor limits, GIL/event-loop serialization overhead when encoding JSON 100k times per ball, and RAM pressure from per-socket TLS/queue buffers.
   - **Plan:** Run a fleet of stateless WS gateway pods behind a Layer-4/7 load balancer (e.g., 20–50 pods × 2k–5k sockets each), tune `ulimit -n`, pre-serialize each ball payload to JSON **bytes once** per pod instead of calling `send_json` 5k times, and fan out via **Redis Pub/Sub / Streams** (G1 foundation already in place) or a dedicated edge fan-out layer (e.g., Centrifugo / NATS / CDN-backed SSE for read-only scoreboards).
2. **PostgreSQL read pressure & connection pool exhaustion during reconnect storms:**
   - A match wicket or mobile network blip causes tens of thousands of simultaneous `?since=<seq>` replays.
   - **Plan:** Put a short-lived **Redis ring buffer / sorted set** (last N balls per match) in front of PostgreSQL so reconnect replays are served from memory without touching Postgres; keep PgBouncer in transaction-pooling mode for writes and use read replicas for cold history.
3. **In-memory rate limiter & innings-summary cache consistency:**
   - Both currently live in process memory (`SlidingWindowRateLimiter`, `_innings_summaries`), so limits and cached summaries aren't shared across multiple pods.
   - **Plan:** Move the sliding-window rate limiter to Redis (`ZSET` / Lua script) and persist innings summaries in PostgreSQL (via Alembic migration) + Redis cache.
4. **LLM rate limits & cost under fan load:**
   - Uncached `"Ask the Match"` questions and moderation calls can saturate LLM RPM quotas and blow up latency/cost.
   - **Plan:** Cache common Q&A prompts keyed by `(match_id, last_seq, normalized_question)`, keep commentary generation strictly once-per-ball (never per-viewer), move async AI work onto a dedicated queue/worker pool, and enforce per-user quotas on `/ask`.
