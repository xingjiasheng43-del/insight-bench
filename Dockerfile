# Stage 1: Build React + Vite frontend
FROM node:22-slim AS frontend-builder
ARG NPM_REGISTRY=
WORKDIR /build/frontend
COPY frontend/package*.json ./
RUN if [ -n "$NPM_REGISTRY" ]; then npm config set registry "$NPM_REGISTRY"; fi \
    && npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Single-container Python FastAPI + Static UI (Sealos-ready)
FROM python:3.12-slim
ARG PIP_INDEX_URL=
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000 \
    INSIGHTBENCH_DATA_DIR=/app/data \
    SESSION_TTL_HOURS=168 \
    DAILY_FREE_QUOTA=20 \
    DAILY_IP_QUOTA=80

# Install Chinese fonts for 300DPI Matplotlib charts & clean Word rendering
RUN apt-get update && apt-get install -y --no-install-recommends \
    fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend/requirements.txt ./backend/requirements.txt
RUN if [ -n "$PIP_INDEX_URL" ]; then \
      pip install --no-cache-dir -i "$PIP_INDEX_URL" -r backend/requirements.txt; \
    else \
      pip install --no-cache-dir -r backend/requirements.txt; \
    fi

COPY backend/ ./backend/
COPY tools/ ./tools/
COPY --from=frontend-builder /build/frontend/dist ./frontend/dist

RUN mkdir -p /app/data/uploads /app/data/exports

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)" || exit 1

CMD ["sh", "-c", "uvicorn app.main:app --app-dir /app/backend --host 0.0.0.0 --port ${PORT:-8000}"]
