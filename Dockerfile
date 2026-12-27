# Stage 1: Build the React + Vite frontend
FROM node:20-alpine AS frontend-builder

WORKDIR /frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build


# Stage 2: FastAPI + WebSocket backend serving the built SPA & PWA assets
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./
COPY --from=frontend-builder /frontend/dist /app/static

EXPOSE 8000

# IMPORTANT: Run exactly 1 worker per container instance so the in-memory
# MatchSimulator does not bowl duplicate balls. Scale horizontally with
# multiple container replicas + REDIS_URL (Redis Pub/Sub, G1) and set
# DISABLE_SIMULATOR=1 on secondary replicas.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]
