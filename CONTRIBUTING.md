# Contributing

Thanks for considering a contribution. This project is a **local BYOK** (bring your own Plaid keys) personal finance app.

## Before you open a PR

- Never commit `.env`, API keys, access tokens, or real bank data
- Prefer changes that keep the Docker Compose path working
- If you add an environment variable, update `.env.example` and the setup docs
- Subpath deploys use `BASE_PATH` (e.g. `/money`). Keep `PROXY_FIX_X_PREFIX=0` when the proxy passes the prefix through in the request path. Do not hardcode origin-root URLs (`/api`, `/login`) in the SPA or Flask redirects.
- Phone overflow: after `npm run build` in `frontend/`, `pytest tests/test_mobile_overflow.py` (needs Playwright + Chromium) asserts `document.documentElement.scrollWidth <= innerWidth` for every tab at 320/375/390/430/1280 under `/money`.
- If you change the database schema, add an Alembic migration (do not edit old migrations in place once they may exist on others' machines)
- If a migration **creates a new schema**, call `grant_fc_bot("<schema>")` after `CREATE SCHEMA` (and `revoke_fc_bot` on downgrade). See [`backend/alembic/README.md`](backend/alembic/README.md). Do not grant `CREATE` to `fc_bot`.
- If you change API routes, note the break in `CHANGELOG.md` under `[Unreleased]`

## Local setup

Follow the [README](README.md) Docker-first quick start, then open [`docs/index.html`](docs/index.html).

## Scope

This app is intentionally single-user and unauthenticated for localhost. Multi-tenant auth / hosted SaaS is out of scope unless discussed first.
