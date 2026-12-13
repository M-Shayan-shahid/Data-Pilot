# Data Pilot — single-container deployment image.
# Stage 1 builds the Next.js frontend as static files; stage 2 serves them
# (and the FastAPI API) from one process and one URL.

# ---------- Stage 1: build the web UI ----------
FROM node:22-slim AS web

WORKDIR /app/web
ENV NEXT_TELEMETRY_DISABLED=1

# Install dependencies from the lockfile for reproducible builds.
COPY web/package.json web/package-lock.json ./
RUN npm ci

# Build a fully static export that calls the API on its own origin.
COPY web/ ./
ENV NEXT_STATIC_EXPORT=1
ENV NEXT_PUBLIC_API_URL=same-origin
RUN npm run build

# ---------- Stage 2: Python API + static UI ----------
FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MPLBACKEND=Agg \
    MPLCONFIGDIR=/tmp/matplotlib \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    SERVE_WEB=1 \
    PORT=8000 \
    ANALYST_DB=/app/data/analyst.db \
    CHARTS_DIR=/app/data/charts

# libgomp is required by the numpy / matplotlib wheels.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Runtime state lives outside the code tree so a non-root container user can write it.
RUN mkdir -p /app/data/charts && chmod -R 777 /app/data

COPY requirements-deploy.txt ./
RUN pip install --no-cache-dir -r requirements-deploy.txt

# Backend modules + bundled sample dataset.
COPY agents.py auth.py cleaning.py generate_data.py graph.py storage.py tools.py tools_general.py ./
COPY sales.csv ./
COPY api ./api

# Static frontend produced in stage 1 (served by FastAPI because SERVE_WEB=1).
COPY --from=web /app/web/out ./web/out

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.getenv('PORT','8000'))" || exit 1

# Honour the platform's PORT (Render, Cloud Run, ...) and fall back to 8000.
CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
