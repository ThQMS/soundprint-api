# soundprint

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

**Identify any song from an audio clip** — upload an MP3, WAV, FLAC, OGG, or M4A file and get back the title, artist, album, release year, and ISRC in under a second.

Built on **Chromaprint** acoustic fingerprinting, the open **AcoustID** catalogue, and **MusicBrainz** metadata. Ships with a React SPA that visualises waveforms, browsable history, and a live stats dashboard.

---

## Features

- **Instant identification** — acoustic fingerprint generated locally via `fpcalc`, looked up against the AcoustID database
- **Rich metadata** — title, artist, album, release year, ISRC, MusicBrainz recording ID; 24 h Redis cache per recording
- **Batch processing** — submit up to 10 files at once; identification runs asynchronously via Celery
- **History** — every request persisted in PostgreSQL; filterable by status and date range with URL-synced query params
- **Stats dashboard** — daily volume chart (Recharts AreaChart), top artists/tracks, key metrics — auto-refreshes every 60 s
- **Waveform visualisation** — Web Audio API decodes the uploaded file; 80-bar SVG waveform animates during identification
- **Rate limiting** — atomic Lua sliding-window per client IP; `Retry-After` header on HTTP 429
- **Observability** — Prometheus metrics (`/metrics`), structured JSON logs (structlog), `X-Request-Id` on every response
- **Production-ready** — multi-stage Dockerfile, Docker Compose stack (API + worker + Postgres + Redis + Flower), non-root user, health endpoint

---

## Stack

| Layer | Technology |
|---|---|
| **API** | FastAPI, Uvicorn, asyncpg, SQLAlchemy 2.0 |
| **Queue** | Celery, Redis (broker + result backend) |
| **Fingerprinting** | Chromaprint / fpcalc, AcoustID REST API |
| **Metadata** | MusicBrainz REST API |
| **Cache / Rate-limit** | Redis (sorted-set sliding window) |
| **DB** | PostgreSQL 16, Alembic migrations |
| **Frontend** | React 18, TypeScript, Vite, CSS Modules |
| **Charts** | Recharts (AreaChart) |
| **Infra** | Docker, Docker Compose, Prometheus |

---

## Architecture

```
Browser / curl
      │
      │  POST /api/v1/identify
      ▼
┌─────────────────────────────────────────────┐
│                 FastAPI (async)              │
│                                             │
│  1. AudioProcessor  — validate + decode     │
│          │  (librosa / soundfile)           │
│          ▼                                  │
│  2. Fingerprinter   — generate PCM hash     │
│          │  (fpcalc subprocess, LRU cache)  │
│          ▼                                  │
│  3. AcoustIDClient  — fingerprint lookup    │
│          │  (httpx, tenacity retry)         │
│          ▼                                  │
│  4. MusicBrainzClient — metadata fetch      │
│          │  (httpx, Redis 24 h cache)       │
│          ▼                                  │
│  5. PostgreSQL      — persist result        │
└─────────────────────────────────────────────┘

POST /api/v1/identify/batch
      │
      └──► Celery worker (sync pipeline, fpcalc subprocess)
                │
                └──► same steps 2–5, separate process
```

Redis is used at three independent layers: **rate-limiter** sorted sets (db 0), **MusicBrainz metadata cache** (db 0), and **Celery broker / result backend** (db 1 / db 2).

---

## Quick Start — Docker

Three commands to run the full stack:

```bash
# 1. Configure environment
cp .env.example .env
# Edit .env — at minimum set:
#   ACOUSTID_API_KEY       → free key from https://acoustid.org/api-key
#   MUSICBRAINZ_USER_AGENT → e.g. "MyApp/1.0 (you@example.com)"

# 2. Start all services
make up          # API :8000 · worker · Postgres · Redis · Flower :5555

# 3. Apply migrations
docker compose exec api alembic upgrade head
```

| Service | URL |
|---|---|
| API + SPA | http://localhost:8000 |
| Swagger UI | http://localhost:8000/docs |
| Flower (Celery) | http://localhost:5555 |
| Prometheus metrics | http://localhost:8000/metrics |

---

## Development Setup

### Prerequisites

| Tool | Notes |
|---|---|
| Python 3.12 | [pyenv](https://github.com/pyenv/pyenv) recommended |
| Node.js 18+ | [nvm](https://github.com/nvm-sh/nvm) recommended |
| fpcalc | `brew install chromaprint` · `apt-get install libchromaprint-tools` |
| PostgreSQL 16 | local or `docker compose up db -d` |
| Redis 7 | local or `docker compose up redis -d` |

### Backend

```bash
# 1. Clone
git clone https://github.com/thque/soundprint-api.git
cd soundprint-api

# 2. Virtual environment
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 3. Install with dev dependencies
make install-dev                   # pip install -e ".[dev]"

# 4. Environment
cp .env.example .env               # fill in DATABASE_URL, REDIS_URL, keys

# 5. Migrate
make migrate                       # alembic upgrade head

# 6. Run
make run                           # uvicorn on http://localhost:8000
```

### Frontend

```bash
cd web
npm install
npm run dev                        # Vite dev server on http://localhost:5173
# Proxy: /api and /health → http://localhost:8000
```

### Both together

```bash
# From the project root — runs uvicorn + Vite concurrently
make dev
```

### Useful commands

```bash
make test-fast                          # pytest, no coverage (fast)
make fmt                                # ruff format + fix
make lint                               # ruff check + mypy
make typecheck                          # mypy strict
make worker                             # Celery worker
make build-web                          # Vite production build → app/static/
make migration m="add index on artist"  # new Alembic revision
make rollback                           # downgrade one step
make db-reset                           # drop + recreate schema
```

---

## API Reference

### `POST /api/v1/identify`

Identify a song from a single audio file.

```bash
curl -s -X POST http://localhost:8000/api/v1/identify \
  -F "audio=@song.mp3" | jq .
```

```json
{
  "status": "identified",
  "confidence": 0.95,
  "request_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "processing_ms": 342,
  "track": {
    "title": "Bohemian Rhapsody",
    "artist": "Queen",
    "album": "A Night at the Opera",
    "release_year": 1975,
    "isrc": "GBUM71029604",
    "musicbrainz_id": "b1d2e3f4-aaaa-bbbb-cccc-000000000000"
  }
}
```

`status` values: `identified` · `not_found` (track null) · `error`

---

### `POST /api/v1/identify/batch`

Submit up to 10 files for asynchronous identification. Returns Celery task IDs immediately (HTTP 202).

```bash
curl -s -X POST http://localhost:8000/api/v1/identify/batch \
  -F "files=@track1.mp3" -F "files=@track2.wav" | jq .
```

```json
{ "task_ids": ["c8e7d9a0-...", "d9f8e0b1-..."], "total": 2 }
```

---

### `GET /api/v1/identify/batch/{task_id}`

Poll a single batch task.

```json
{ "task_id": "c8e7d9a0-...", "status": "done", "identification_id": "3fa85f64-...", "error": null }
```

`status` values: `pending` · `processing` · `done` · `error`

---

### `GET /api/v1/history`

Paginated history of all identification requests.

```bash
# With filters
curl "http://localhost:8000/api/v1/history?status=identified&page=2&page_size=10"
curl "http://localhost:8000/api/v1/history?date_from=2026-06-01T00:00:00&date_to=2026-06-30T23:59:59"
```

Query params: `page` (default 1) · `page_size` (1–100, default 20) · `status` · `date_from` · `date_to`

```json
{
  "items": [ { "id": "...", "status": "identified", "confidence": 0.95, "track": { "..." }, "processing_ms": 342, "file_size_bytes": 8943221, "audio_duration_seconds": 354.3, "created_at": "2026-06-01T10:00:00Z" } ],
  "total": 1042,
  "page": 1,
  "page_size": 20,
  "total_pages": 53
}
```

---

### `GET /api/v1/stats`

Aggregate statistics cached in Redis for 5 minutes.

```json
{
  "total_identifications": 1042,
  "identified_today": 74,
  "identified_this_week": 312,
  "success_rate": 0.855,
  "avg_processing_ms": 384.2,
  "top_artists": [ { "artist": "Queen", "count": 38 } ],
  "top_tracks":  [ { "title": "Bohemian Rhapsody", "artist": "Queen", "count": 12 } ],
  "daily_volume": [ { "date": "2026-06-01", "count": 74, "identified": 63 } ]
}
```

---

### `GET /health`

Checked by Docker and load balancers. Returns HTTP 503 when critical dependencies (DB, fpcalc) are unavailable.

```json
{
  "status": "healthy",
  "checks": { "database": true, "redis": true, "fpcalc": true },
  "version": "1.0.0"
}
```

`status` values: `healthy` · `degraded` (Redis down, DB+fpcalc ok) · `unhealthy` (HTTP 503)

---

## Configuration

Copy `.env.example` to `.env` and edit the values below.

| Variable | Default | Required | Description |
|---|---|---|---|
| `DATABASE_URL` | — | ✓ | PostgreSQL DSN (`postgresql+asyncpg://...`) |
| `REDIS_URL` | `redis://localhost:6379/0` | | Redis DSN for cache and rate limiter |
| `ACOUSTID_API_KEY` | — | ✓ | Free key from [acoustid.org/api-key](https://acoustid.org/api-key) |
| `ACOUSTID_API_URL` | `https://api.acoustid.org/v2/lookup` | | Override for self-hosted mirrors |
| `MUSICBRAINZ_USER_AGENT` | — | ✓ | `App/Version (contact)` — required by MusicBrainz policy |
| `MUSICBRAINZ_API_URL` | `https://musicbrainz.org/ws/2` | | Override for mirrors |
| `CORS_ORIGINS` | `["*"]` | | JSON array of allowed origins — lock down in production |
| `RATE_LIMIT_REQUESTS` | `3` | | Max requests per window per IP |
| `RATE_LIMIT_WINDOW` | `1` | | Sliding window in seconds |
| `MAX_FILE_SIZE_MB` | `25` | | Upload size limit; HTTP 413 above this |
| `CELERY_BROKER_URL` | `redis://localhost:6379/1` | | Celery task broker |
| `CELERY_RESULT_BACKEND` | `redis://localhost:6379/2` | | Celery result storage |
| `APP_VERSION` | `1.0.0` | | Shown in `/health` and OpenAPI docs |
| `DEBUG` | `false` | | Enables verbose error responses and SQL logging |

---

## Testing

```bash
# Inside Docker — mirrors CI environment exactly
make test

# Locally (faster, no Docker)
pytest                          # full suite with coverage
pytest -m unit                  # no I/O, very fast
pytest -m integration           # SQLite in-memory + AsyncMock Redis
pytest -m "not slow"            # skip audio encoding tests
pytest -x --no-cov -q          # fail-fast, no report
```

After running, open `htmlcov/index.html` for line-by-line coverage.

**Markers:**

| Marker | Description |
|---|---|
| `unit` | Subprocess and Redis mocked — no I/O at all |
| `integration` | Full request stack; SQLite in-memory + AsyncMock Redis |
| `slow` | Tests that perform real audio encoding; opt-in |

**Isolation strategy:** every `db_session` function rolls back automatically. Identify-route tests use a `_reset_db` autouse fixture that commits a `DELETE` first, because the route itself commits records outside the test transaction. History/stats tests insert via `flush()` so the final `rollback()` cleans up everything.

---

## Performance

| Operation | Typical latency |
|---|---|
| End-to-end `/identify` | **300–500 ms** (dominated by fpcalc + AcoustID round-trip) |
| fpcalc fingerprint generation | ~100–200 ms for a 30 s clip |
| AcoustID lookup (network) | ~100–250 ms |
| MusicBrainz fetch — cache miss | ~80–150 ms |
| MusicBrainz fetch — cache hit | < 5 ms (Redis, 24 h TTL) |
| Stats endpoint — cache miss | ~20–50 ms (single aggregate query) |
| Stats endpoint — cache hit | < 3 ms (Redis, 5 min TTL) |

**Rate limiting:** AcoustID's free tier allows 3 requests/second per API key. The sliding-window rate limiter enforces the same limit per client IP via a single atomic Lua script — no pipeline race conditions.

**Scaling:** the API and worker are stateless. Spin up additional replicas behind a load balancer and point additional Celery workers at the `fingerprint` queue. `worker_max_tasks_per_child=100` recycles worker processes to prevent librosa memory growth.

---

## License

MIT © 2026
