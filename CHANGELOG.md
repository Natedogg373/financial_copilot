# Changelog

All notable changes to this project will be documented here.

Format based on [Keep a Changelog](https://keepachangelog.com/). Versioning follows [SemVer](https://semver.org/) once a public release is tagged.

## [Unreleased]

### Added

- Home **Illiquid** section for manual assets Plaid cannot see (`core.illiquid_assets`, `illiquid_valuations`, `illiquid_lots`). Kinds: private equity, real estate, other. **Only held/exercised lots × FMV (or a lump-sum mark) count** in the Illiquid total and net worth. Option `equity_grants` stay for expiration tracking and contribute $0.
- Pie drill-down on Home for cash, investments, retirement, illiquid, and liabilities (account + institution, amount and %).
- Per-account **Hide from totals** (`core.accounts.is_hidden`) that Plaid sync never overwrites, plus suspected-duplicate flags (`suspected_duplicate_of_id`, `keep_duplicate`) so a Discover reconnect copy of a Capital One card is excluded until you hide it or keep both.
- Per-institution **Reconnect** using Plaid Link update mode (same Item, accounts, and history; no public-token exchange)
- Human-readable Plaid errors (`error_code` plus UI copy instead of the raw HTTP dump)
- Soft disconnect by default (unlink at Plaid, keep local history); `?purge=true` for a hard delete that refuses to wipe data if Plaid remove failed
- Duplicate-link guard: exchange returns 409 when Link metadata matches an existing Item (especially ones that need Reconnect)
- Production root `Dockerfile`: multi-stage Vite build + gunicorn serving SPA and API on `$PORT` (default 3007)
- Container entrypoint runs idempotent `alembic upgrade head` before gunicorn
- Optional `APP_PASSWORD` gate (`/login`, signed HttpOnly session cookie, `/logout`); `GET /health` stays open
- `GET /health` JSON with database connectivity; ProxyFix for reverse proxies
- MIT `LICENSE`, `SECURITY.md`, and this changelog
- Docker-first setup docs; localhost / no-auth warnings
- Startup warnings when `SECRET_KEY` is still the example default or Plaid keys are missing

### Fixed

- `POST /api/sync/all` retries `sync_error` items instead of only `active`
- Failed sync rolls back partial core writes, then records a friendly error
- Investment-only Items (e.g. a 401k) continue to holdings when `transactions/sync` is not supported
- `transactions/sync` `removed` entries accepted as objects or bare ids
- Live net worth / today's balances ignore inactive (soft-disconnected) accounts
- Hidden accounts and unconfirmed duplicate copies are excluded from net worth, section pies, spending, and cashflow marts; sync can still update their balances without un-hiding them
