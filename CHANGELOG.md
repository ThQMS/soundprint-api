# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.0] - 2026-06-23

### Added

- **Audio identification** — `POST /api/v1/identify` accepts MP3, WAV, FLAC, OGG,
  and M4A and returns title, artist, album, release year, ISRC, and MusicBrainz ID.
- **Acoustic fingerprinting** via Chromaprint / `fpcalc`, looked up against the
  open AcoustID catalogue, with metadata enrichment from MusicBrainz.
- **Batch processing** — `POST /api/v1/identify/batch` accepts up to 10 files and
  runs identification asynchronously through Celery, with per-task polling.
- **History** — every request persisted in PostgreSQL; `GET /api/v1/history`
  with pagination and `status` / `date_from` / `date_to` filters.
- **Stats dashboard** — `GET /api/v1/stats` with daily volume, top artists/tracks,
  success rate, and average latency (Redis-cached for 5 minutes).
- **Rate limiting** — atomic Lua sliding-window per client IP with `Retry-After`.
- **Observability** — Prometheus metrics at `/metrics`, structured JSON logging
  (structlog), and an `X-Request-Id` on every response.
- **Health checks** — `GET /health` reporting database, Redis, and fpcalc status.
- **React 19 + TypeScript SPA** — waveform visualisation, browsable history, and
  a live stats dashboard (Recharts).
- **Infrastructure** — multi-stage Dockerfile (non-root), Docker Compose stack
  (API + worker + Postgres + Redis + Flower), and Alembic migrations.

[Unreleased]: https://github.com/ThQMS/soundprint-api/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/ThQMS/soundprint-api/releases/tag/v1.0.0
