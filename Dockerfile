# syntax=docker/dockerfile:1

# ── Stage 1: builder ─────────────────────────────────────────────────────────
# Compiles C extensions and builds the wheel; nothing from this stage leaks
# into the final image except the virtualenv directory.
FROM python:3.12-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
        gcc \
        libpq-dev \
        nodejs \
        npm \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

# Isolated virtualenv keeps site-packages easy to copy as a single directory.
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

RUN pip install --upgrade pip --quiet

# Copy package manifest first so dependency installation is cached separately
# from application source changes.
COPY pyproject.toml README.md ./

# ── Frontend build ────────────────────────────────────────────────────────
# Layer-cache npm deps separately from source so a JS change doesn't
# re-run npm ci, and a Python-only change skips the frontend entirely.
COPY web/package*.json web/
RUN cd web && npm ci
COPY web/ web/
RUN cd web && npm run build
# Output lands in ../app/static (= /build/app/static) per vite.config.ts

# ── Python app ────────────────────────────────────────────────────────────
# Hatchling needs the source package to exist when building the wheel.
COPY app/ ./app/

# Install only production dependencies (no [dev] extras).
RUN pip install --no-cache-dir .

# ── Stage 2: runtime ─────────────────────────────────────────────────────────
# Lean production image: no compilers, no build headers.
FROM python:3.12-slim AS runtime

# libchromaprint-tools → fpcalc binary (audio fingerprinting)
# ffmpeg              → librosa audio decoding backend
# libsndfile1         → soundfile Python package runtime
# curl                → HEALTHCHECK probe
RUN apt-get update && apt-get install -y --no-install-recommends \
        libchromaprint-tools \
        ffmpeg \
        libsndfile1 \
        curl \
    && rm -rf /var/lib/apt/lists/*

# Copy the entire virtualenv (installed packages + app package from the wheel).
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Non-root user for least-privilege operation.
RUN groupadd -r appuser && useradd -r -g appuser -d /app appuser

WORKDIR /app
RUN chown appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
