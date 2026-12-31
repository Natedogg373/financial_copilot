# Changelog

All notable changes to this project will be documented here.

Format based on [Keep a Changelog](https://keepachangelog.com/). Versioning follows [SemVer](https://semver.org/) once a public release is tagged.

## [Unreleased]

### Added

- Production root `Dockerfile`: multi-stage Vite build + gunicorn serving SPA and API on `$PORT` (default 3007)
- Container entrypoint runs idempotent `alembic upgrade head` before gunicorn
- Optional `APP_PASSWORD` gate (`/login`, signed HttpOnly session cookie, `/logout`); `GET /health` stays open
- `GET /health` JSON with database connectivity; ProxyFix for reverse proxies
- MIT `LICENSE`, `SECURITY.md`, and this changelog
- Docker-first setup docs; localhost / no-auth warnings
- Startup warnings when `SECRET_KEY` is still the example default or Plaid keys are missing
