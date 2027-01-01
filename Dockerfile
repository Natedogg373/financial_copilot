# Multi-stage production image: Vite SPA + Flask/gunicorn on one port.
# Build: docker build -t financial-copilot .
# Run:   docker run --rm -p 3007:3007 -e DATABASE_URL=... -e SECRET_KEY=... ...

# --- Frontend build (relative assets + runtime window.__BASE_PATH__; do not set VITE_API_BASE) ---
FROM node:20-alpine AS frontend

WORKDIR /frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build

# --- Python runtime ---
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=3007 \
    STATIC_FOLDER=/app/static

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ .
COPY --from=frontend /frontend/dist /app/static
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 3007

ENTRYPOINT ["/entrypoint.sh"]
