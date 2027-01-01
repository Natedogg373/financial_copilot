# Financial Copilot

Local **bring-your-own-key (BYOK)** personal finance app: **Plaid Link → Postgres → Flask API → React UI**.

- **Home** — link institutions, sync accounts/transactions, inspect balances, hide duplicates, track illiquid assets (held private shares at FMV; unexercised options are $0)
- **Budget** — monthly spend vs goals; recategorize a charge or apply a merchant rule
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
| [Taxes](docs/taxes.html) | Filing-year prep + prior-year archive |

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

One production container serves the built React SPA and the Flask API on a single port (default **3007**). On start it runs `alembic upgrade head` against `DATABASE_URL`, then gunicorn with access and error logs on stdout (`--capture-output` so Python tracebacks land in the same stream Coolify shows).

1. Point Coolify at this repo’s root `Dockerfile` (or build `docker build -t financial-copilot .`).
2. Attach a Postgres service and set env vars (**names only — never commit values**):

| Variable | Notes |
|----------|--------|
| `DATABASE_URL` | SQLAlchemy URL (`postgresql+psycopg://…`) |
| `SECRET_KEY` | Long random string (signs the session cookie) |
| `TOKEN_ENCRYPTION_KEY` | Fernet key for Plaid tokens at rest |
| `PLAID_CLIENT_ID` / `PLAID_SECRET` / `PLAID_ENV` | BYOK Plaid credentials |
| `PLAID_PRODUCTS` / `PLAID_OPTIONAL_PRODUCTS` / `PLAID_COUNTRY_CODES` | Optional overrides |
| `PLAID_REDIRECT_URI` / `PLAID_WEBHOOK_URL` / `PLAID_TRANSACTIONS_DAYS_REQUESTED` | Optional; with `BASE_PATH` set, redirect/webhook URLs are derived from the forwarded host if unset |
| `FRONTEND_ORIGIN` | Public app origin (same-origin SPA; set to your Coolify URL) |
| `APP_PASSWORD` | Shared password gate (recommended on any non-localhost host) |
| `BASE_PATH` | Optional prefix (`/money`) when a proxy passes `/money/...` through. Empty = origin root |
| `PORT` | Listen port (default `3007`; Coolify may inject this) |
| `DEFAULT_USER_ID` / `DEFAULT_USER_EMAIL` | Single-user bootstrap |
| `PROXY_FIX_X_*` | Hop counts. Keep `PROXY_FIX_X_PREFIX=0` (default) when the proxy does **not** strip the prefix |

3. Publish only on your tailnet (or equivalent private network). Health check: `GET /health` (no auth; includes `database` status). With `BASE_PATH=/money`, the app is at `/money/` and `/money/health` is also open; root `/health` stays for the platform healthcheck.
4. Open the app URL → `/login` (or `/money/login`) when `APP_PASSWORD` is set → SPA at `/` (or `/money/`) with `/api/*` same-origin (prefixed when `BASE_PATH` is set). **← Portfolio** always goes to `/` on the same origin.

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
- Reads: accounts (incl. hide / keep-duplicate), transactions, holdings, home overview, marts
- Illiquid: generic manual assets (`core.illiquid_assets` / valuations / lots); option grants are reference-only
- Forecast: chart, assumptions, retirement, insertions
- Tax: years, documents (upload/download), items, ISO exercises
- Budget: monthly actuals, goals, recategorize (one charge or merchant)
- Cards: spend-profile, wallet-suggestions
- Recurring: subscription-style merchant summary

See [docs/api.html](docs/api.html) for details.

## Sandbox → production

1. Put Development/Production keys in `.env`
2. Set `PLAID_ENV=production` (or `development`)
3. Restart the API and **re-Link** real institutions (sandbox Items do not carry over)

Details: [docs/sandbox-to-prod.html](docs/sandbox-to-prod.html).

## Manual illiquid assets (SQL)

Illiquid is generic — private equity today, home value later — and **only held/exercised quantity or a lump-sum mark counts**. Option grants can be stored for expiration tracking but add **$0**. Do not commit real holdings; insert locally:

```sql
-- Private company: 1,000 held shares × $4.25 FMV = $4,250 in net worth
INSERT INTO core.illiquid_assets (user_id, kind, name, legal_name)
VALUES (1, 'private_equity', 'Example Co.', 'Example Co. Inc.');

INSERT INTO core.illiquid_valuations (user_id, asset_id, as_of_date, price_per_unit, notes)
VALUES (1, 1, '2026-12-31', 4.25, '409A example');

INSERT INTO core.illiquid_lots (user_id, asset_id, quantity, cost_basis, acquired_notes)
VALUES (1, 1, 1000, 1200, 'Early exercise');

-- Optional: grants for expiration only (not valued)
INSERT INTO core.equity_grants (
  user_id, asset_id, grant_code, grant_type, total_shares, vested_shares,
  exercised_shares, strike_price, expiration_date
) VALUES (1, 1, 'ISO-1', 'ISO', 5000, 2500, 0, 1.10, '2028-06-01');

-- Home (later): lump-sum mark, no lots. Mortgage liability is not modeled yet.
INSERT INTO core.illiquid_assets (user_id, kind, name)
VALUES (1, 'real_estate', 'Primary residence');
INSERT INTO core.illiquid_valuations (user_id, asset_id, as_of_date, total_value)
VALUES (1, 2, '2026-12-01', 450000);

-- Hide a duplicate Plaid account from totals (UI: account → Hide from totals)
UPDATE core.accounts SET is_hidden = true WHERE id = 42;
```

After SQL inserts, run **Sync all** or `POST /api/sync/marts` so Home net worth picks up the new marks.

## Merchant category rules (SQL)

Budget, forecast category history, and the spending mart share one classifier. Rules live in `core.merchant_category_rules` (unique on `user_id, pattern, match_type`). Overrides for a single charge live in `core.transaction_category_overrides` and are **not** Plaid fields — sync upserts cannot erase them.

Category keys: `spend:groceries`, `spend:dining`, `spend:housing`, `spend:transportation`, `spend:travel`, `spend:entertainment`, `spend:medical`, `spend:fees`, `spend:general`. `match_type` is `exact` or `contains` (`*` is a wildcard; contains uses word boundaries).

```sql
-- History + future: "Example Market" → Groceries
INSERT INTO core.merchant_category_rules
  (user_id, pattern, match_type, category_key, priority, enabled, is_default)
VALUES
  (1, 'example market', 'contains', 'spend:groceries', 200, true, false)
ON CONFLICT (user_id, pattern, match_type) DO UPDATE
SET category_key = EXCLUDED.category_key,
    enabled = true,
    priority = EXCLUDED.priority,
    updated_at = now();

-- One charge only (use core.transactions.id and plaid_transaction_id)
INSERT INTO core.transaction_category_overrides
  (user_id, transaction_id, plaid_transaction_id, account_id, amount, txn_date,
   name_normalized, category_key)
VALUES
  (1, 123, 'synthetic-plaid-id', 10, 12.34, '2027-01-02', 'example market', 'spend:dining');
```

Budget recomputes on read. Refresh marts with `POST /api/sync/marts` (or Sync all) after SQL so `mart.spending_by_category_monthly` matches. Default rules are seeded per user on boot; they are data, not hard-coded onto transactions.

## Notes

- Single personal user (`DEFAULT_USER_ID`); schema is still keyed by `user_id`.
- Plaid access tokens are encrypted at rest with Fernet when `TOKEN_ENCRYPTION_KEY` is set.
- Free Plaid tiers often limit linked Items (e.g. 10) — iterate in sandbox first.
- License: [MIT](LICENSE). Security: [SECURITY.md](SECURITY.md). Changes: [CHANGELOG.md](CHANGELOG.md).
