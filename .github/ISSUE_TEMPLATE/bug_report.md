---
name: Bug report
about: Report something that isn't working as expected
title: "[Bug]: "
labels: bug
assignees: ""
---

## Description

A clear and concise description of the bug.

## Steps to reproduce

1. ...
2. ...
3. ...

## Expected behavior

What you expected to happen.

## Actual behavior

What actually happened. Include the `X-Request-Id` from the response header and
any error message or stack trace.

## Reproduction details

- **Endpoint**: (e.g. `POST /api/v1/identify`)
- **Audio format / size**: (e.g. MP3, 4 MB) — if relevant
- **Sample request** (redact secrets):

```bash
curl -s -X POST http://localhost:8000/api/v1/identify -F "audio=@song.mp3"
```

## Environment

- soundprint version / commit:
- Deployment: [ ] Docker Compose  [ ] local dev  [ ] other
- OS:
- Python / Node version:

## Additional context

Logs, screenshots, or anything else that helps.
