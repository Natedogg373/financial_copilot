# Financial Copilot

Local **bring-your-own-key (BYOK)** personal finance app: **Plaid Link → Postgres → Flask API → React UI**.

- **Home** — link institutions, sync accounts/transactions, inspect balances
- **Future** — project spend, income, liquid cash, and retirement
- **Subscriptions** — recurring merchants inferred from transaction history
- **Card optimizer** — rank catalog cards against your spend and wallet

Start in **Plaid sandbox**, then flip env vars when you are ready to link real institutions.

## Important

- **Auth model.** Local docker-compose has **no login** (localhost only). For a self-hosted Coolify deploy, set `APP_PASSWORD` so a shared password gate protects the SPA and API (see below). Still prefer a private tailnet; this is not multi-user auth.
- **Your keys.** Each person runs their own copy and supplies their own Plaid credentials in `.env`.
- **Not financial advice.** Forecasts and card rankings are estimates for personal experimentation. This project is not affiliated with Plaid, banks, or card issuers.

See [SECURITY.md](SECURITY.md) for secret handling and disclosure guidance.

## Prerequisites

| Tool | Notes |
|------|--------|
| [Docker Desktop](https://www.docker.com/products/docker-desktop/) | Primary way to run Postgres + the API |
| Node.js 20+ | Frontend (`npm install` / `npm run dev`) |
| Plaid account | Sandbox keys from the [Plaid Dashboard](https://dashboard.plaid.com/developers/keys) |

Optional (non-Docker API): Python 3.11+ and a local Postgres 16.

## Documentation

Open [`docs/index.html`](docs/index.html) in a browser (static HTML; not served by the app):

| Start here | Then dig in |
|------------|-------------|
| [Overview](docs/index.html) | [Architecture](docs/architecture.html) · [Data model](docs/data-model.html) · [API](docs/api.html) |
| [Setup](docs/setup.html) | [Sandbox → prod](docs/sandbox-to-prod.html) |
| [Card optimizer](docs/card-optimizer.html) | Prefill API + browser ranking |
| [Future / forecast](docs/future-forecast.html) | Assumptions, insertions, retirement |

## Quick start (Docker)

### 1. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and set at least:

- `PLAID_CLIENT_ID` / `PLAID_SECRET` (sandbox keys)
- `PLAID_ENV=sandbox`
- `SECRET_KEY` to a long random string
- `TOKEN_ENCRYPTION_KEY` (recommended):

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 2. Start Postgres + API

With Docker Desktop running:

```bash
docker compose up --build
```

- API: http://localhost:5001  
- Health: http://localhost:5001/api/health  

Migrations run automatically on API boot.

### 3. Start the UI

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 — **Connect institution** and use Plaid sandbox login (`user_good` / `pass_good`).

### 4. Smoke test

1. `curl -s http://localhost:5001/api/health` returns OK
2. Home: link a sandbox bank, then sync — accounts/transactions appear
3. Future / Subscriptions / Card optimizer tabs load without API errors

## Alternative: API without Docker

macOS + Homebrew Postgres only (see comments in [`scripts/dev-api.sh`](scripts/dev-api.sh)):

```bash
createuser -h localhost copilot || true
createdb -h localhost -O copilot financial_copilot || true
psql -h localhost -d postgres -c "ALTER USER copilot WITH PASSWORD 'copilot';" || true
./scripts/dev-api.sh
```

Then run the frontend as above. Prefer Docker if you are not already set up with local Postgres.

## Self-hosted (Coolify) deploy

One production container serves the built React SPA and the Flask API on a single port (default **3007**). On start it runs `alembic upgrade head` against `DATABASE_URL`, then gunicorn.

1. Point Coolify at this repo’s root `Dockerfile` (or build `docker build -t financial-copilot .`).
2. Attach a Postgres service and set env vars (**names only — never commit values**):

| Variable | Notes |
|----------|--------|
| `DATABASE_URL` | SQLAlchemy URL (`postgresql+psycopg://…`) |
| `SECRET_KEY` | Long random string (signs the session cookie) |
| `TOKEN_ENCRYPTION_KEY` | Fernet key for Plaid tokens at rest |
| `PLAID_CLIENT_ID` / `PLAID_SECRET` / `PLAID_ENV` | BYOK Plaid credentials |
| `PLAID_PRODUCTS` / `PLAID_OPTIONAL_PRODUCTS` / `PLAID_COUNTRY_CODES` | Optional overrides |
| `PLAID_REDIRECT_URI` / `PLAID_TRANSACTIONS_DAYS_REQUESTED` | Optional |
| `FRONTEND_ORIGIN` | Public app origin (same-origin SPA; set to your Coolify URL) |
| `APP_PASSWORD` | Shared password gate (recommended on any non-localhost host) |
| `PORT` | Listen port (default `3007`; Coolify may inject this) |
| `DEFAULT_USER_ID` / `DEFAULT_USER_EMAIL` | Single-user bootstrap |
| `PROXY_FIX_X_*` | Optional ProxyFix hop counts (defaults are fine behind Coolify) |

3. Publish only on your tailnet (or equivalent private network). Health check: `GET /health` (no auth; includes `database` status).
4. Open the app URL → `/login` when `APP_PASSWORD` is set → SPA at `/` with `/api/*` same-origin.

Local `docker compose` + Vite proxy is unchanged: leave `APP_PASSWORD` empty.

## Project layout

| Path | Purpose |
|------|---------|
| `backend/` | Flask app, Plaid client, ingest + marts + forecast + cards, Alembic |
| `frontend/` | Vite + React + Plaid Link |
| `Dockerfile` | Production single-container image (SPA + API) |
| `docker/` | Container entrypoint (migrations then gunicorn) |
| `docs/` | Living HTML documentation |
| `docker-compose.yml` | Postgres 16 + API (local dev) |

## API surface (summary)

- Plaid: link-token (new or update-mode), exchange, reconnect, items, soft disconnect
- Sync: item / all / marts / webhook
- Reads: accounts, transactions, holdings, marts
- Forecast: chart, assumptions, retirement, insertions
- Cards: spend-profile, wallet-suggestions
- Recurring: subscription-style merchant summary

See [docs/api.html](docs/api.html) for details.

## Sandbox → production

1. Put Development/Production keys in `.env`
2. Set `PLAID_ENV=production` (or `development`)
3. Restart the API and **re-Link** real institutions (sandbox Items do not carry over)

Details: [docs/sandbox-to-prod.html](docs/sandbox-to-prod.html).

## Notes

- Single personal user (`DEFAULT_USER_ID`); schema is still keyed by `user_id`.
- Plaid access tokens are encrypted at rest with Fernet when `TOKEN_ENCRYPTION_KEY` is set.
- Free Plaid tiers often limit linked Items (e.g. 10) — iterate in sandbox first.
- License: [MIT](LICENSE). Security: [SECURITY.md](SECURITY.md). Changes: [CHANGELOG.md](CHANGELOG.md).
