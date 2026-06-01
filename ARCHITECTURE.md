# music-fingerprint-api — Architecture

## Overview

REST API for audio fingerprinting and song identification using AcoustID and MusicBrainz.
Built with FastAPI (async), PostgreSQL via asyncpg, Redis, and Celery.

---

## Implementation History

### Backend

| # | Component | File(s) | Notes |
|---|-----------|---------|-------|
| 1.0 | Project scaffold | `pyproject.toml`, directory structure | |
| 1.1 | Settings | `app/core/config.py` | Pydantic-settings `Settings` singleton |
| 2.0 | Logging | `app/core/logging.py` | structlog, JSON prod / colorized dev, service context processor |
| 2.1 | Exceptions | `app/core/exceptions.py` | `AppBaseError` hierarchy + single FastAPI exception handler |
| 2.2 | Rate limiter | `app/core/rate_limiter.py` | Redis sorted-set sliding window, per-IP |
| 3.0 | DB models | `app/models/db.py` | `Track`, `IdentificationRequest`, `get_session` async generator |
| 3.1 | Schemas | `app/models/schemas.py` | Pydantic v2 response models |
| 3.2 | API deps | `app/api/deps.py` | `get_db` alias, `check_rate_limit` dependency |
| 3.3 | Routes: identify | `app/api/routes/identify.py` | |
| 3.4 | Routes: history | `app/api/routes/history.py` | `selectinload` for async relationship |
| 3.5 | Routes: stats | `app/api/routes/stats.py` | single aggregate query with `case()` |
| 3.6 | Routes: health | `app/api/routes/health.py` | |
| 3.7 | App entry point | `app/main.py` | lifespan, route registration, exception handler |
| 3.8 | Celery worker | `app/workers/celery_app.py`, `app/workers/tasks.py` | |
| 4.0 | Services: audio processor | `app/services/audio_processor.py` | async `validate_and_decode`, `get_audio_format_info` |
| 4.1 | Alembic migrations | `alembic/env.py`, `alembic/versions/` | |
| 4.2 | Fingerprinter — rewrite | `app/services/fingerprinter.py` | `asyncio.create_subprocess_exec` → fpcalc `-raw -stdin`; PCM int16 conversion; 30 s timeout; `@lru_cache` on stdout parser; `OrderedDict` LRU (maxsize=256) keyed on MD5 of PCM bytes; `check_fpcalc_available()` health probe |
| 4.3 | AcoustID client — rewrite | `app/services/acoustid_client.py` | `AcoustIDResult` dataclass; persistent `httpx.AsyncClient` (10 s); POST form-encoded; tenacity 3-attempt exponential retry (1–4 s) on `httpx.RequestError` only; filters score ≥ 0.5; returns `list[AcoustIDResult]` sorted desc; async context manager |
| 4.4 | MusicBrainz client — rewrite | `app/services/musicbrainz_client.py` | `TrackMetadata` dataclass (+`isrc` field); persistent `httpx.AsyncClient` (8 s); Redis cache 24 h by `recording_id` (`json.dumps(asdict(...))`); constructor-injected Redis client; `inc=releases+artist-credits+isrcs`; 404 → `None`, other errors → log + `None` |
| 4.5 | Rate limiter + deps — rewrite | `app/core/rate_limiter.py`, `app/api/deps.py` | Lua script executes 6 Redis commands atomically (no pipeline race); `is_allowed(key) → (bool, retry_after)`; `get_remaining(key) → int`; unique members via `itertools.count()`; `get_rate_limiter` provider; `RateLimitDep`, `DbDep`, `RedisDep` `Annotated` aliases |
| 5.1 | Routes: identify — rewrite + batch | `app/api/routes/identify.py`, `app/workers/tasks.py`, `app/models/schemas.py` | `POST /identify`: field `audio`, `request_id` UUID bound to structlog context, `X-Processing-Time-Ms` + `X-Request-Id` headers, `async with` clients, `track_is_new` flag guards selective `db.refresh`; `POST /identify/batch`: up to 10 files, base64-encodes bytes for JSON serializer, stubs `IdentificationRequest` per file then enqueues Celery task, returns 202; `GET /identify/batch/{task_id}`: `AsyncResult` state mapped to `pending/processing/done/error`; `BatchSubmitResponse` + `TaskStatusResponse` schemas added; `tasks.py` updated to base64 content, librosa decode from `BytesIO`, new service interfaces (`AcoustIDResult`, `TrackMetadata`), own Redis connection from `settings.redis_url` |
| 5.2 | Routes: history, stats, health — rewrite | `app/api/routes/history.py`, `app/api/routes/stats.py`, `app/api/routes/health.py`, `app/models/schemas.py` | **history**: `date_from`/`date_to` datetime filters, `selectinload` for Track join, `DbDep`; **stats**: 4 queries — main aggregate (total/identified/not\_found/errors/today/week/avg in one `SELECT`), top-10 artists (`GROUP BY track.artist`), top-10 tracks (`GROUP BY track.title, track.artist`), Redis 5 min cache (`stats:all:v1`) with `model_dump_json`/`model_validate_json`; `ArtistCount` + `TrackCount` schemas added to `StatsResponse`; **health**: 3 checks (database `SELECT 1`, Redis `PING`, `Fingerprinter.check_fpcalc_available()`), status logic: all ok → `healthy`, critical (DB+fpcalc) ok → `degraded`, any critical fail → `unhealthy` + HTTP 503; `HealthResponse` simplified to `{status, checks: dict, version}` |
| 5.3 | App entry point — rewrite | `app/main.py`, `app/core/config.py` | **lifespan**: `setup_logging()` → DB ping + `create_all` (dev guard) → Redis ping → log version/env on startup; `aclose()` + uptime log on shutdown; **middlewares** (reverse-order registration): GZip (min 1 KB, innermost) → `RequestLoggingMiddleware` (method/path/status/duration\_ms) → `RequestIDMiddleware` (UUID per request bound to structlog contextvars + `X-Request-Id` header) → `CORSMiddleware` (outermost, origins from `cors_origins` setting); **exception handlers**: `AppBaseError` → `{"error": detail, "code": snake\_case\_class\_name}` + `Retry-After` header for 429; `RequestValidationError` → 422 with `exc.errors()` list; `Exception` → 500 hiding detail in production (`settings.debug` guard); `_error_code()` regex converts `AcoustIDError` → `acoust_id_error`; `cors_origins: list[str]` added to `Settings` |
| 6.1 | Celery worker — sync rewrite | `app/workers/celery_app.py`, `app/workers/tasks.py`, `app/services/sync_acoustid_client.py`, `app/services/sync_musicbrainz_client.py`, `pyproject.toml` | **celery\_app**: `result_expires=3600`, `task_routes` → `"fingerprint"` queue, `worker_max_tasks_per_child=100` (librosa memory-leak guard), `task_acks_late=True`, default `max_retries=3` + `retry_delay=5`; **task** new signature `(file_path, original_filename, ip_address)` — fully sync, no `asyncio.run`; `_fingerprint_file()` calls `subprocess.run(["fpcalc", …, file_path])` directly (no PCM conversion, no librosa); `create_engine(+psycopg2)` + `sessionmaker` for sync DB; task creates its own `IdentificationRequest` (route no longer pre-creates stub); exponential retry `countdown=2**retries`; `os.unlink(file_path)` in `finally`; batch route updated to write `NamedTemporaryFile` and pass path instead of base64; **sync\_acoustid\_client**: `httpx.Client`, same tenacity retry, re-uses `AcoustIDResult`; **sync\_musicbrainz\_client**: `httpx.Client`, `redis.Redis` (sync), re-uses `TrackMetadata` + `_cache_key` from async module; `psycopg2-binary>=2.9` added to deps |
| 7.1 | Test infrastructure | `tests/conftest.py`, `pyproject.toml` | **conftest**: `ACOUSTID_API_KEY` + `MUSICBRAINZ_USER_AGENT` set via `os.environ.setdefault` before any app import; `_test_engine` = `sqlite+aiosqlite:///:memory:` with `StaticPool` (single shared in-memory DB); `_create_tables` session-scoped autouse fixture runs `Base.metadata.create_all/drop_all`; `db_session` function-scoped `AsyncSession` with `rollback()` on exit for isolation without schema churn; `mock_redis` `AsyncMock` covers `ping/get/set/zcount/aclose`, sync `pipeline()` with async `execute`, `eval()` → `[1, 0]` (rate limiter allowed); `async_client` overrides `get_db` + `get_redis` deps and wraps `httpx.AsyncClient(ASGITransport(app))`; `sample_audio_wav` + `sample_audio_mp3` generate 30 s 440 Hz sine wave with numpy + soundfile (MP3 write falls back to WAV bytes on libsndfile < 1.1.0); `mock_acoustid` returns `[AcoustIDResult(score=0.95, …)]`; `mock_musicbrainz` returns a full `TrackMetadata`; **pyproject.toml**: `asyncio_default_fixture_loop_scope = "session"` (shared event loop for DB fixtures); markers `unit`, `integration`, `slow` registered |
| 7.2 | Test suite | `tests/test_fingerprinter.py`, `tests/test_identify.py`, `tests/test_history.py` | **test_fingerprinter** (`unit`): `_clear_caches` autouse resets `@lru_cache` + `OrderedDict` LRU; `test_generate_returns_fingerprint_and_duration` patches `asyncio.create_subprocess_exec` with an async side-effect returning a `MagicMock` proc; `test_generate_raises_on_fpcalc_not_found` uses `side_effect=FileNotFoundError()`; `test_generate_raises_on_timeout` uses `side_effect=asyncio.TimeoutError()` (raised synchronously in the `wait_for` argument position, caught by the `except asyncio.TimeoutError` clause); `test_fpcalc_available_returns_bool` patches `app.services.fingerprinter.shutil.which`; **test_identify** (`integration`): `_reset_db` autouse commits `DELETE` before each test (route commits records that persist past `rollback()`); services mocked at route import path (`app.api.routes.identify.*`); `AcoustIDClient`/`MusicBrainzClient` are `AsyncMock` instances (their `__aenter__` returns `self` by default); rate-limit 429 test overrides `mock_redis.eval` to `[0, 5]` within the test body; `test_identify_saves_to_database` queries `db_session` after the route commits and asserts exactly 1 row; `test_batch_enqueues_tasks` patches `identify_audio_task.delay` with `side_effect` list; **test_history** (`integration`): all fixture data inserted via `flush()` so `db_session.rollback()` cleans up automatically — no truncation fixture needed; stats test verifies aggregate counts and `top_artists`/`top_tracks` list content; history tests verify pagination (`total`, `items` count, second-page size) and per-status filtering |
| 8.0 | Docker + Compose | `Dockerfile`, `docker-compose.yml`, `.env.example`, `Makefile` | **Dockerfile** (multi-stage): `builder` = `python:3.12-slim` + `gcc libpq-dev` → creates `/opt/venv`, runs `pip install .` (production deps only); `runtime` = fresh `python:3.12-slim` + `libchromaprint-tools` (fpcalc) + `ffmpeg` (librosa backend) + `libsndfile1` (soundfile) + `curl` (healthcheck) → copies `/opt/venv` from builder, creates non-root `appuser`, `HEALTHCHECK` via `curl /health`, `CMD uvicorn … --host 0.0.0.0 --port 8000`; **docker-compose.yml**: `api` (port 8000, `env_file: .env`, `depends_on db+redis service_healthy`), `worker` (same image, `celery -A … worker -Q fingerprint -c 2`), `db` (postgres:16-alpine, named volume `postgres_data`, `pg_isready` healthcheck), `redis` (redis:7-alpine, named volume `redis_data`, `redis-cli ping` healthcheck), `flower` (mher/flower, port 5555, broker from `${CELERY_BROKER_URL}`); **.env.example**: all 14 Settings fields documented with purpose comments, Docker-internal hostnames (`db`, `redis`), Redis databases split across dbs 0/1/2; **Makefile**: `up/down/logs` added, `test` updated to `docker compose run --rm api pytest --cov=app`, `lint` updated to `ruff check . && mypy app/` |

### Frontend

| # | Component | File(s) | Notes |
|---|-----------|---------|-------|
| F.1 | Frontend — React SPA | `web/` | Vite + React 18 + TypeScript; **stack**: `react-router-dom@6` (BrowserRouter, 3 routes), `recharts` (BarChart), `clsx`, `lucide-react`; **no Tailwind** — CSS Modules por componente; **proxy dev**: `/api` + `/health` → `http://localhost:8000` via `vite.config.ts`; **pages**: `IdentifyPage` (DropZone drag-and-drop, WaveformVisualizer via Web Audio API, ResultCard / NotFoundCard), `HistoryPage` (tabela paginada + filtros por status/data), `StatsPage` (grid de MetricCards + VolumeChart + TopArtistsList); **hooks**: `useIdentify` (FSM idle/loading/success/error), `useHistory` (página + filtros → `GET /history`), `useStats` (`GET /stats`), `useWebAudio` (AudioContext, extrai 200 peaks de amplitude); **lib**: `api.ts` (fetch wrapper tipado), `utils.ts` (formatDuration/Ms/Date, isValidAudioFile), `constants.ts`; **types**: `api.types.ts` (espelha todos os schemas Pydantic do backend) |
| F.1.2 | Frontend — design tokens + reset | `web/src/styles/tokens.css`, `web/src/styles/reset.css`, `web/index.html`, `web/src/main.tsx` | `tokens.css`: 28 custom properties — paleta dark (`--bg-primary` … `--bg-card`), `--border`/`--border-hover` em rgba, `--accent` #7c6ff7 + hover/dim, semânticos success/warning/error/info, tipografia (`--font-sans: Inter`, `--font-mono: JetBrains Mono`), border-radius scale (sm/md/lg/full), transition scale (fast/slow); `reset.css`: reset moderno — box-sizing herdado, margin/padding zero global, `line-height: 1.5`, `-webkit-font-smoothing`, `img/canvas/svg display:block`, `input/button/textarea/select font:inherit`, `button cursor:pointer border:none`, `a color:inherit`, `table border-collapse`; Inter importado via `<link>` no `<head>` do `index.html` (preconnect fonts.googleapis + fonts.gstatic); `main.tsx` importa `tokens.css` → `reset.css` como primeiros dois imports antes de qualquer React ou app code |
| F.2.0 | Frontend — contrato de tipos + cliente API | `web/src/types/api.types.ts`, `web/src/lib/api.ts` | **api.types**: 4 interfaces — `TrackResponse` (title/artist/album/release_year/isrc/musicbrainz_id), `IdentificationResponse` (status/confidence/track/processing_ms/request_id), `HistoryItem` (+file_size_bytes, +audio_duration_seconds, +confidence), `HistoryResponse` (+total_pages), `StatsResponse` (total_identifications/identified_today/identified_this_week/success_rate/avg_processing_ms/top_artists/top_tracks/daily_volume); **api.ts**: `APIError extends Error` com campo `status: number`; `BASE = import.meta.env.VITE_API_URL ?? ''`; `request<T>` lança `APIError` com `body.detail ?? res.statusText`; objeto `api` com 4 métodos — `identify(file)` → FormData POST `/api/v1/identify`, `history(Record<string,string>)` → URLSearchParams GET, `stats()`, `health()`; hooks e componentes atualizados para novos nomes (`score`→`confidence`, `processing_time_ms`→`processing_ms`, `duration_seconds`→`audio_duration_seconds`) |
| F.3.1 | Frontend — UI primitivos | `web/src/components/ui/Button.tsx`, `Badge.tsx`, `Card.tsx`, `Spinner.tsx` (+ `.module.css`) | **Button**: variants `primary/ghost/danger`, sizes `sm/md/lg`, props `loading` (mostra `<Spinner size="sm"/>` + desabilita), `icon?: LucideIcon`, `fullWidth`; active `scale(0.97)`; primary usa `--accent`, ghost usa `transparent`; **Badge**: `BadgeVariant = success/warning/error/neutral/info`; helper `statusToBadge`; dot colorido 4px antes do texto; **Card**: `hoverable` border accent no hover (transition 200ms), padding 20px; **Spinner**: SVG `stroke-dasharray` animado, 3 sizes (16/24/40px), cor `--accent`; **StatusBadge** migrado para `variant`/`statusToBadge`; **PaginationBar** migrado de `secondary` → `ghost` |
| F.3.2 | Frontend — Layout + roteamento | `web/src/components/layout/Header.tsx`, `Layout.tsx` (+ `.module.css`), `web/src/App.tsx`, `web/src/lib/constants.ts` | **Header**: logo `Music2` + "soundprint", nav Identify/History/Stats, active = underline accent + cor accent via `::after`, right section `<Badge neutral>v1.0</Badge>` + ícone Github; sticky 56px, `--bg-secondary`, `--border`; **Layout**: `<Header/>` + `<main>` 1100px centrado, `padding 0 24px`, `padding-top 48px`, usa tokens CSS; **App**: `<BrowserRouter>` + `<Navigate to="/" replace />` para `path="*"`; **constants**: `APP_NAME`, `APP_VERSION`, `GITHUB_URL`; `MAX_FILE_SIZE_MB` 50→25; `ACCEPTED_MIME` array; `ACCEPTED_EXT` string; `DropZone`/`utils` migrados |
| F.4.1 | Frontend — useWebAudio + WaveformVisualizer | `web/src/hooks/useWebAudio.ts`, `web/src/components/identify/WaveformVisualizer.tsx` (+ `.module.css`) | **useWebAudio(file)**: `useEffect` reativo ao `file` param; `AudioContext` + `decodeAudioData`; 80 barras normalizadas (max-abs por bloco); retorna `{ waveform: number[], duration }`; cleanup `ctx.close()`; **WaveformVisualizer**: SVG responsivo `viewBox 0 0 797 64`, barras `7×3px gap`, `rx 1.5`, min-height 3px, `fill var(--accent)`; idle = `opacity 0.4`; animating = `@keyframes pulse` (0.4→1→0.4, 1.2s) com `animationDelay: i*30ms` inline; **IdentifyPage** migrado para novo hook (remove `analyze/clear`), waveform condição `length > 0`, `animating={state.status === 'loading'}` |
| F.4.2 | Frontend — DropZone rewrite | `web/src/components/identify/DropZone.tsx` (+ `.module.css`) | FSM interno `idle→dragging→selected→uploading→error`; `isUploading`/`error` props externos; estado derivado: `error && file`→error, `localError`→error, `file`→selected, `dragging`→dragging; **idle**: `UploadCloud`, texto instrucional, hint formatos/tamanho; **dragging**: borda accent sólida, bg `--accent-dim`, `scale(1.02)`; **selected**: `FileMusic` + nome + meta + `WaveformVisualizer` idle + botões Identify/Clear; **uploading**: waveform animando + `"Analyzing"` ellipsis CSS (`::after` steps(4,end)); **error**: `AlertCircle` + mensagem + botão danger "Try again"; valida MIME+tamanho via `isValidAudioFile`; `<input hidden>` gerenciado por ref; `IdentifyPage` simplificado (remove waveform/actions/loading externos) |
| F.4.3 | Frontend — ResultCard + NotFoundCard + useIdentify + IdentifyPage | `web/src/components/identify/ResultCard.tsx`, `NotFoundCard.tsx` (+ css), `web/src/hooks/useIdentify.ts`, `web/src/pages/IdentifyPage.tsx` (+ css), `web/src/lib/api.ts` | **useIdentify**: state `idle/uploading/identified/not_found/error`; expõe `result, error, rateLimitSeconds`; 429 extrai `Retry-After` header via `APIError.retryAfter`; **api.ts**: `APIError` ganhou campo `retryAfter?: number`; `request()` lê header `Retry-After` em 429s; **ResultCard**: capa 80×80 `coverartarchive.org/release-group/{mbid}/front-250`, fallback círculo accent-dim com inicial do artista; Badge success + `N% match`; título 20px/500, artista 15px, álbum·ano 13px; divider; grid 2-col `<dl>` ISRC/MusicBrainz(link externo)/Processing; botão "Identify another"; animação slideIn 350ms; **NotFoundCard**: `SearchX` + Badge warning + dicas de qualidade + "Try again"; **IdentifyPage**: título "Music fingerprinting"; DropZone max-width 560px centrado; banner 429 com countdown `setInterval`; `key` trick para remount do DropZone no reset; seção "How it works" 3 cards (UploadCloud/Fingerprint/Music2); `<title>` via `useEffect` |
| F.5.1 | Frontend — History page | `web/src/hooks/useHistory.ts`, `web/src/components/history/HistoryFilters.tsx`, `HistoryTable.tsx`, `PaginationBar.tsx` (+ css), `web/src/pages/HistoryPage.tsx` (+ css), `web/src/lib/utils.ts` | **useHistory**: `useSearchParams` como fonte de verdade (filtros linkáveis); debounce 300ms via `setTimeout`; expõe `data, isLoading, error, page, filters, setPage, setFilters`; **HistoryFilters**: select All/Identified/Not Found/Error + inputs datetime-local From/To + botão "Clear" condicional; **HistoryTable**: cols Status/Track/Confidence/Duration/Size/Time; `ConfBar` inline (track 64px + valor % mono); cores success/warning/error por threshold; hover `--bg-tertiary`; empty state "No identifications yet"; 5 skeleton rows shimmer (`@keyframes shimmer`, `background-size: 400px`); **PaginationBar**: "Showing N–M of Total" + "Page X of Y" + Prev/Next com icon + label; **utils**: `formatFileSize`, `relativeTime` (`Intl.RelativeTimeFormat en`) adicionados |
| F.6.1 | Frontend — Stats page | `web/src/hooks/useStats.ts`, `web/src/components/stats/MetricCard.tsx`, `VolumeChart.tsx`, `TopArtistsList.tsx` (+ css), `web/src/pages/StatsPage.tsx` (+ css) | **useStats**: `setInterval(refetch, 60s)` + cleanup; `refetch` via `useCallback`; expõe `data, isLoading, error, refetch`; **MetricCard**: `icon: LucideIcon` top-right, `trend` com `ArrowUp` verde / `ArrowDown` vermelho, `bg-secondary` sem borda; **VolumeChart**: `AreaChart` 2 áreas (total sutil + identified accent 0.3 opacity via `linearGradient`), `CustomTooltip` com data/total/identified/%, cores via `getComputedStyle(document.documentElement)`, `daily_volume.slice(-14)`; **TopArtistsList**: genérico `{ name, subtext?, count }`, rank número, barra proporcional max=100%, opacidade decrescente `1-(i/n)*0.55`; usado para top artists e top tracks; **StatsPage**: grid 4 MetricCards (Activity/CheckCircle2/Timer/Zap), VolumeChart full-width, grid 2 TopArtistsLists, botão Refresh com `RotateCcw` spinning via CSS class, rodapé "Refreshes automatically every 60 seconds" |
| F.7.1 | Frontend integration | `web/vite.config.ts`, `app/main.py`, `Makefile`, `Dockerfile` | **vite.config.ts**: `build.outDir = '../app/static'`, `build.emptyOutDir = true` (proxy já existia); **main.py**: imports `Path`, `FileResponse`, `StaticFiles`; after routers mounts `/assets` → `static/assets/` e registra catch-all `/{full_path:path}` → `index.html` (somente se `static/` existe, logo desenvolvimento sem build não é afetado); **Makefile**: `install-dev` (antigo `dev`), `build-web`, `dev-web`, `dev` → `npx concurrently --kill-others "uvicorn ... --reload" "cd web && npm run dev"`; **Dockerfile builder**: adiciona `nodejs npm` ao apt-get; copia `web/package*.json` + `npm ci` + `web/` + `npm run build` antes de `COPY app/` para aproveitar layer cache |
| F.7.2 | Frontend — polish + a11y | `tokens.css`, `Button/Badge/Tooltip/HistoryTable.module.css`, `IdentifyPage.module.css`, `Layout.tsx/module.css`, `DropZone.tsx`, `HistoryTable.tsx`, `HistoryPage.tsx`, `ResultCard.tsx/module.css` | **CSS tokens**: `--success/warning/error/info-dim` + `--color-white` adicionados; todas as cores hardcoded removidas — `rgba()` → `var(--*-dim)` ou `color-mix(in srgb, var(--x) N%, transparent)`; **Layout**: health check `api.health()` no mount + `window online/offline` events; banner amarelo sticky "API is currently degraded" + banner vermelho "You are offline" (ambos com `role`); **DropZone**: `role="button"`, `tabIndex={0}`, `onKeyDown Enter/Space`, `aria-busy={isUploading}`, `role="alert"` no span de erro; **HistoryTable**: `<caption class="srOnly">`, `scope="col"` em todos os `<th>`, `aria-busy={isLoading}` na `<table>`, tooltip "Confidence score returned by AcoustID" no ConfBar; **HistoryPage**: `role="alert"` no erro; **ResultCard**: botão Copy com `Check/Copy` icons, tooltip dinâmico "Copy ID"→"Copied!" 2s, `Tooltip` no badge de confiança, `aria-label` no copyBtn |

---

## Key Design Decisions

### Async stack
- FastAPI + SQLAlchemy 2.0 async (asyncpg for Postgres, aiosqlite for tests)
- All DB sessions via `get_session` async generator; no sync ORM calls in request handlers
- Blocking work (librosa decode) offloaded to `ThreadPoolExecutor`; fpcalc runs as an async subprocess

### Data model
- `Track` — deduplicated by `musicbrainz_id` (upsert on identify)
- `IdentificationRequest` — one row per API call, FK to Track (SET NULL on delete)
- UUID primary keys generated client-side (`default=uuid.uuid4`)

### Identification pipeline (`/api/v1/identify`)
1. `AudioProcessor.validate_and_decode(file)` — checks MIME type, reads in 1 MB chunks, decodes with librosa at 44 100 Hz mono via thread executor → `(audio_array, duration, file_size)`
2. `Fingerprinter.generate(audio_array)` — converts to PCM int16, pipes to `fpcalc -raw -stdin` via `asyncio.create_subprocess_exec`; checks MD5-keyed LRU cache first to skip fpcalc on duplicate audio
3. `AcoustIDClient.lookup(fingerprint, duration)` — POST to AcoustID with tenacity retry on network errors; returns results sorted by score, filtered ≥ 0.5
4. `MusicBrainzClient.get_recording(recording_id)` — checks Redis 24 h cache before hitting MusicBrainz; returns `TrackMetadata` with title, artist, album, release year, ISRC
5. Track upsert → `IdentificationRequest` commit

### HTTP clients
- Both `AcoustIDClient` and `MusicBrainzClient` own a persistent `httpx.AsyncClient` created in `__init__` and closed via `aclose()` / async context manager
- Persistent clients reuse TCP connections across requests; timeouts are set at client level (10 s AcoustID, 8 s MusicBrainz)

### Resilience
- **AcoustID**: tenacity retries on `httpx.RequestError` (connection/timeout) with exponential backoff 1–4 s, 3 attempts total; `HTTPStatusError` (4xx/5xx) is converted to `AcoustIDError` before tenacity sees it so HTTP errors never retry
- **MusicBrainz**: best-effort enrichment — 404 returns `None`, all other errors log a warning and return `None` so a degraded MusicBrainz does not fail the identification

### Rate limiting
- Redis sorted-set per IP; key format `acoustid:{ip}` (or `acoustid:global` for shared limits)
- Single Lua script runs atomically: `ZREMRANGEBYSCORE` + `ZADD` + `ZCARD` + `EXPIRE` + optional `ZRANGE WITHSCORES` for retry-after calculation — zero race conditions vs. the previous pipeline approach
- `SlidingWindowRateLimiter` is injected with explicit `requests` and `window_seconds` (reads from `settings` at the dep layer, not inside the class)
- `RateLimitExceededError` carries `retry_after_seconds`; exception handler sets `Retry-After` header

### Caching strategy
| Layer | Mechanism | Key | TTL |
|-------|-----------|-----|-----|
| Fingerprint dedup | `OrderedDict` LRU (maxsize=256) | MD5 of PCM bytes | process lifetime |
| fpcalc stdout parse | `@functools.lru_cache(maxsize=256)` | stdout text | process lifetime |
| MusicBrainz metadata | Redis `SET … EX` | `musicbrainz:recording:{id}` | 24 h |

### Dependency injection
`deps.py` exposes three providers (`get_db`, `get_redis`, `get_rate_limiter`) and three `Annotated` aliases (`DbDep`, `RedisDep`, `RateLimitDep`). Routes declare deps as type annotations; the `= None` default is a Python ordering workaround that FastAPI ignores when resolving `Annotated[..., Depends(...)]`.

### Error handling
Single `@app.exception_handler(AppBaseError)` covers the entire custom hierarchy. Each subclass carries its HTTP status code as a class attribute; `AcoustIDError` can override per-instance.

### Testing
- SQLite in-memory via `aiosqlite` (`Base.metadata.create_all`, no Alembic in tests)
- Required env vars (`ACOUSTID_API_KEY`, `MUSICBRAINZ_USER_AGENT`) set via `os.environ.setdefault` at top of `conftest.py`, before any app imports
- `mock_redis.pipeline()` is `MagicMock` (sync), `.execute` is `AsyncMock` — matches redis-py async behaviour
- Services mocked at route import path, not at definition path

---

## Directory Structure

```
music-fingerprint-api/
├── app/
│   ├── api/
│   │   ├── deps.py                  # get_db, get_redis, get_rate_limiter, RateLimitDep
│   │   └── routes/
│   │       ├── health.py
│   │       ├── history.py
│   │       ├── identify.py
│   │       └── stats.py
│   ├── core/
│   │   ├── config.py
│   │   ├── exceptions.py
│   │   ├── logging.py
│   │   └── rate_limiter.py          # Lua atomic sliding window
│   ├── models/
│   │   ├── db.py
│   │   └── schemas.py
│   ├── services/
│   │   ├── acoustid_client.py       # AcoustIDResult, tenacity retry, POST
│   │   ├── audio_processor.py
│   │   ├── fingerprinter.py         # async subprocess, MD5 LRU cache
│   │   └── musicbrainz_client.py    # TrackMetadata, Redis 24h cache
│   ├── workers/
│   │   ├── celery_app.py
│   │   └── tasks.py
│   └── main.py
├── alembic/
│   ├── versions/
│   │   └── a1b2c3d4e5f0_create_initial_tables.py
│   └── env.py
├── tests/
│   ├── conftest.py
│   ├── test_fingerprinter.py
│   ├── test_history.py
│   └── test_identify.py
├── Makefile
├── alembic.ini
└── pyproject.toml
```
