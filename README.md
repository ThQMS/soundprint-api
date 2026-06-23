# soundprint

[![CI](https://github.com/ThQMS/soundprint-api/actions/workflows/ci.yml/badge.svg)](https://github.com/ThQMS/soundprint-api/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-green)](LICENSE)

**Identify any song from an audio clip** — upload an MP3, WAV, FLAC, OGG, or M4A file and get back the title, artist, album, release year, and ISRC in under a second.

Built on **Chromaprint** acoustic fingerprinting, the open **AcoustID** catalogue, and **MusicBrainz** metadata. Ships with a React SPA that visualises waveforms, browsable history, and a live stats dashboard.

---

## Table of Contents

- [Features](#features)
- [Stack](#stack)
- [Architecture](#architecture)
  - [System overview](#system-overview)
  - [Identification pipeline](#identification-pipeline-sequence)
  - [Batch processing](#batch-processing-flow)
  - [Request lifecycle & middleware](#request-lifecycle--middleware)
  - [Data model](#data-model)
  - [Deployment topology](#deployment-topology)
- [Quick Start — Docker](#quick-start--docker)
- [Development Setup](#development-setup)
- [API Reference](#api-reference)
- [Configuration](#configuration)
- [Testing](#testing)
- [Performance](#performance)
- [Contributing](#contributing)
- [License](#license)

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
| **Frontend** | React 19, TypeScript, Vite, CSS Modules |
| **Charts** | Recharts (AreaChart) |
| **Infra** | Docker, Docker Compose, Prometheus |

---

## Architecture

### System overview

```mermaid
flowchart LR
    subgraph client["Client"]
        B["Browser SPA / curl"]
    end

    subgraph api["FastAPI (async)"]
        R["Routes<br/>identify · history · stats · health"]
        SVC["Services<br/>AudioProcessor · Fingerprinter<br/>AcoustIDClient · MusicBrainzClient"]
        RL["Rate limiter<br/>(Lua sliding window)"]
    end

    subgraph worker["Celery worker"]
        T["Batch task<br/>(sync pipeline)"]
    end

    subgraph data["Stateful services"]
        PG[("PostgreSQL 16")]
        RD[("Redis")]
    end

    subgraph ext["External APIs"]
        AID["AcoustID"]
        MB["MusicBrainz"]
    end

    FP["fpcalc<br/>(Chromaprint)"]

    B -->|"POST /identify"| R
    B -->|"POST /identify/batch"| R
    R --> RL
    RL --> RD
    R --> SVC
    R -.->|"enqueue"| RD
    RD -.->|"broker"| T
    SVC --> FP
    T --> FP
    SVC --> AID
    SVC --> MB
    T --> AID
    T --> MB
    SVC --> PG
    T --> PG
    SVC -->|"24h cache"| RD
    MB -.->|"metadata"| SVC
    AID -.->|"recording id"| SVC
```

Redis serves **three independent roles**: the **rate-limiter** sorted sets (db 0), the **MusicBrainz metadata cache** (db 0), and the **Celery broker / result backend** (db 1 / db 2).

### Identification pipeline (sequence)

The synchronous `POST /api/v1/identify` path, step by step:

```mermaid
sequenceDiagram
    autonumber
    actor U as Client
    participant API as FastAPI
    participant AP as AudioProcessor
    participant FP as Fingerprinter (fpcalc)
    participant AID as AcoustID
    participant MB as MusicBrainz
    participant RD as Redis
    participant PG as PostgreSQL

    U->>API: POST /identify (audio file)
    API->>RD: rate-limit check (Lua)
    alt over limit
        API-->>U: 429 + Retry-After
    end
    API->>AP: validate + decode (librosa, 44.1kHz mono)
    AP-->>API: PCM array, duration, size
    API->>FP: generate fingerprint
    Note over FP: MD5-keyed LRU cache<br/>skips fpcalc on duplicate audio
    FP-->>API: Chromaprint fingerprint
    API->>AID: lookup(fingerprint, duration)
    AID-->>API: results (score ≥ 0.5, sorted)
    API->>RD: GET musicbrainz:recording:{id}
    alt cache miss
        API->>MB: get_recording(id)
        MB-->>API: TrackMetadata
        API->>RD: SET ... EX 24h
    end
    API->>PG: upsert Track + insert IdentificationRequest
    API-->>U: 200 {status, confidence, track, processing_ms}
```

### Batch processing flow

`POST /api/v1/identify/batch` accepts up to 10 files, returns HTTP 202 immediately, and processes each file in a separate worker process:

```mermaid
flowchart TD
    A["POST /identify/batch<br/>(up to 10 files)"] --> B["Write each file to<br/>NamedTemporaryFile"]
    B --> C["Enqueue Celery task<br/>per file → 'fingerprint' queue"]
    C --> D["202 Accepted<br/>{ task_ids, total }"]
    C -.->|"Redis broker (db 1)"| E["Celery worker pool"]
    E --> F["fpcalc subprocess<br/>(sync)"]
    F --> G["AcoustID + MusicBrainz<br/>(sync clients)"]
    G --> H["Persist IdentificationRequest"]
    H --> I["os.unlink(temp file)"]
    H -.->|"result backend (db 2)"| J["GET /identify/batch/{task_id}<br/>pending · processing · done · error"]
```

> `worker_max_tasks_per_child=100` recycles worker processes to bound librosa memory growth. Tasks retry up to 3× with exponential backoff (`countdown = 2 ** retries`).

### Request lifecycle & middleware

Every request passes through the middleware stack (registered in reverse order, so CORS is outermost):

```mermaid
flowchart LR
    REQ["Request"] --> CORS["CORS"]
    CORS --> RID["RequestID<br/>(X-Request-Id, structlog bind)"]
    RID --> LOG["RequestLogging<br/>(method · path · status · duration)"]
    LOG --> GZ["GZip (min 1 KB)"]
    GZ --> H["Route handler"]
    H --> RESP["Response<br/>+ X-Request-Id + X-Processing-Time-Ms"]
```

Exceptions are funnelled through a single handler: `AppBaseError` subclasses carry their own HTTP status; 429s attach `Retry-After`; unexpected errors return 500 and hide details unless `DEBUG=true`.

### Data model

```mermaid
erDiagram
    TRACK ||--o{ IDENTIFICATION_REQUEST : "identified as"

    TRACK {
        uuid id PK
        string musicbrainz_id UK
        string title
        string artist
        string album
        int release_year
        string isrc
    }

    IDENTIFICATION_REQUEST {
        uuid id PK
        uuid track_id FK "SET NULL on delete"
        string status "identified · not_found · error"
        float confidence
        int processing_ms
        int file_size_bytes
        float audio_duration_seconds
        string ip_address
        datetime created_at
    }
```

`Track` rows are deduplicated by `musicbrainz_id` (upsert on identify). Each API call writes exactly one `IdentificationRequest`. UUID primary keys are generated client-side.

### Deployment topology

The Docker Compose stack:

```mermaid
flowchart TB
    subgraph compose["docker compose"]
        API["api<br/>:8000 (uvicorn)<br/>serves API + SPA"]
        WK["worker<br/>celery -Q fingerprint"]
        FL["flower<br/>:5555"]
        DB[("db<br/>postgres:16-alpine")]
        RD[("redis<br/>redis:7-alpine")]
    end

    API -->|"asyncpg"| DB
    API -->|"cache + rate-limit"| RD
    API -->|"enqueue"| RD
    WK -->|"consume broker"| RD
    WK -->|"psycopg2"| DB
    FL -->|"monitor broker"| RD

    API -.->|"HEALTHCHECK<br/>curl /health"| API
    DB -.->|"pg_isready"| DB
    RD -.->|"redis-cli ping"| RD
```

For a full design rationale — caching strategy, resilience, dependency injection, and the complete implementation history — see [`ARCHITECTURE.md`](ARCHITECTURE.md).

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
git clone https://github.com/ThQMS/soundprint-api.git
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

## Contributing

Contributions are welcome! Please read [`CONTRIBUTING.md`](CONTRIBUTING.md) for the
development setup, quality gate, and pull-request process, and note the
[Code of Conduct](CODE_OF_CONDUCT.md). Security issues should follow
[`SECURITY.md`](SECURITY.md). Release notes live in [`CHANGELOG.md`](CHANGELOG.md).

---

## License

[MIT](LICENSE) © 2026 ThQMS
