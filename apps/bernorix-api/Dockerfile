# ── Bernorix API — Production Dockerfile ─────────────────────────
#
# Build context: repo root  (docker build -f apps/bernorix-api/Dockerfile .)
# Base: python:3.12-slim — lighter than full python (~120 MB vs ~330 MB),
#       while keeping common C libraries (libffi, libssl) needed by
#       numpy/scipy/PyMuPDF wheels.

FROM python:3.12-slim AS builder

WORKDIR /app

# Install system libs required by numpy/scipy at import time.
# These are NOT build dependencies — scipy's manylinux wheels link
# against libgfortran5/libopenblas dynamically, so we need them in
# the runtime image regardless.  Installing here AND keeping in the
# final stage keeps the layer cache warm for iterative builds.
RUN apt-get update -qq && apt-get install -y -qq \
    libgfortran5 \
    libopenblas0 \
  && rm -rf /var/lib/apt/lists/*

# ── Layer 1: dependencies (cached until requirements.txt changes) ─
COPY apps/bernorix-api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && \
    pip check --verbose

# ── Layer 2: application code ────────────────────────────────────
COPY apps/bernorix-api/app ./app

# ── Runtime user (non-root, Render-compatible) ───────────────────
RUN addgroup --system --gid 1001 app && \
    adduser --system --uid 1001 --gid 1001 app && \
    chown -R app:app /app
USER app

EXPOSE 8000

# Render free-tier has ~512 MB RAM — 1 worker is optimal.
# Health checks & auto-scaling are handled by Render's infrastructure.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]

# ── Usage ─────────────────────────────────────────────────────────
# Build:   docker build -t bernorix-api -f apps/bernorix-api/Dockerfile .
# Run:     docker run -p 8000:8000 -e OPENROUTER_API_KEY=sk-or-... bernorix-api
# Test:    curl http://localhost:8000/api/v1/health
