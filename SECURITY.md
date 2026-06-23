# Security Policy

## Supported Versions

The latest released minor version receives security fixes.

| Version | Supported |
|---------|-----------|
| 1.0.x   | ✅        |
| < 1.0   | ❌        |

## Reporting a Vulnerability

**Please do not open a public issue for security vulnerabilities.**

Report privately via one of the following:

- **GitHub Security Advisories** — open a draft advisory at
  [github.com/ThQMS/soundprint-api/security/advisories/new](https://github.com/ThQMS/soundprint-api/security/advisories/new)
  (preferred).
- **Email** — `thqms@jeitofrio.com.br` with the subject line
  `[SECURITY] soundprint-api`.

Please include:

- A description of the vulnerability and its impact.
- Steps to reproduce (proof of concept, affected endpoint, sample payload).
- The affected version or commit.

### What to expect

- **Acknowledgement** within 72 hours.
- An initial assessment and severity rating within 7 days.
- Coordinated disclosure: a fix is released before public details are shared,
  and reporters are credited unless they prefer to remain anonymous.

## Scope & Hardening Notes

This is a portfolio/reference project. When deploying it yourself:

- Never commit a real `.env`; keep secrets (API keys, DSNs) out of version control.
- Lock down `CORS_ORIGINS` — the default `["*"]` is for local development only.
- Place the API behind TLS and a reverse proxy in production.
- Keep `DEBUG=false` in production to avoid leaking verbose error details.
- The built-in rate limiter is per-IP; pair it with infrastructure-level limits
  for public deployments.
