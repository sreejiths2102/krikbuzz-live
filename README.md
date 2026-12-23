# Krikbuzz Live

Monorepo scaffold for Krikbuzz Live (see [spec.md](spec.md)).

## Structure

- `backend/` — FastAPI, async SQLAlchemy + PostgreSQL (`asyncpg`), PyJWT, passlib/bcrypt, pytest, httpx
- `frontend/` — React + Vite + Tailwind CSS (mobile-first)
- `.env.example` — Required environment variable template (`DATABASE_URL`, `JWT_SECRET`, `LLM_API_KEY`)

## Quick start

Copy `.env.example` to `.env` and fill in your values.

### Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Verify health check:

```bash
cd backend
pytest
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```
