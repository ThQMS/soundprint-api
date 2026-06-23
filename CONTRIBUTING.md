# Contributing to soundprint

Thanks for taking the time to contribute! This document explains how to set up
the project, the standards we follow, and how to open a pull request.

By participating, you agree to abide by our [Code of Conduct](CODE_OF_CONDUCT.md).

## Ways to contribute

- **Report a bug** — open an issue using the *Bug report* template.
- **Request a feature** — open an issue using the *Feature request* template.
- **Submit a fix or feature** — fork, branch, and open a pull request.

For anything large, please open an issue to discuss the approach before writing
code, so we can avoid duplicated or wasted effort.

## Development setup

### Prerequisites

| Tool | Version |
|------|---------|
| Python | 3.12 |
| Node.js | 18+ |
| fpcalc | `brew install chromaprint` · `apt-get install libchromaprint-tools` |
| PostgreSQL | 16 (or `docker compose up db -d`) |
| Redis | 7 (or `docker compose up redis -d`) |

### Backend

```bash
git clone https://github.com/ThQMS/soundprint-api.git
cd soundprint-api
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
make install-dev                   # pip install -e ".[dev]"
cp .env.example .env               # fill in DATABASE_URL, REDIS_URL, keys
make migrate
make run
```

### Frontend

```bash
cd web
npm install
npm run dev
```

## Quality gate

Every pull request must pass the same checks that CI runs. Run them locally
before pushing:

```bash
# Backend
make fmt        # ruff format + autofix
make lint       # ruff check + mypy (strict)
make test       # pytest with coverage

# Frontend
cd web
npm run lint    # eslint
npm run build   # tsc -b && vite build
```

If `make lint` or `make test` fails locally, it will fail in CI — fix it before
opening the PR.

### Test markers

| Marker | Description |
|--------|-------------|
| `unit` | Subprocess and Redis mocked — no I/O |
| `integration` | Full request stack; SQLite in-memory + AsyncMock Redis |
| `slow` | Real audio encoding; opt-in |

```bash
pytest -m unit              # fast
pytest -m "not slow"        # skip audio encoding tests
```

## Coding standards

- **Python** — formatted and linted with [Ruff](https://docs.astral.sh/ruff/);
  fully type-annotated and checked with `mypy --strict`.
- **TypeScript/React** — linted with ESLint; the build must type-check (`tsc -b`).
- Keep functions small and focused; match the style of the surrounding code.
- Add or update tests for any behavior change.
- Update `README.md` and `CHANGELOG.md` (under `## [Unreleased]`) when relevant.

## Commit messages

We follow [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<optional scope>): <description>

feat(identify): support M4A uploads
fix(rate-limiter): correct Retry-After header on 429
docs(readme): add deployment diagram
```

Common types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci`, `perf`.

Write clear messages — avoid `wip`, `fix`, or `asdf`.

## Pull request process

1. Fork the repo and create a branch from `master`
   (e.g. `feat/batch-progress` or `fix/cors-default`).
2. Make your changes, keeping the quality gate green.
3. Fill in the pull request template (what changed, why, how it was tested).
4. Link any related issues (`Closes #123`).
5. Ensure CI is green — a maintainer will review and merge.

## License

By contributing, you agree that your contributions will be licensed under the
[MIT License](LICENSE) that covers this project.
