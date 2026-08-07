# Financial Copilot

Local **bring-your-own-key (BYOK)** personal finance app: **Plaid Link → Postgres → Flask API → React UI**.

- **Home** — link institutions, sync accounts/transactions, inspect balances
- **Future** — project spend, income, liquid cash, and retirement
- **Subscriptions** — recurring merchants inferred from transaction history
- **Card optimizer** — rank catalog cards against your spend and wallet

Start in **Plaid sandbox**, then flip env vars when you are ready to link real institutions.

## Important

- **Localhost only.** The API has **no authentication**. Do not expose it to the internet or a shared network.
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

## Project layout

| Path | Purpose |
|------|---------|
| `backend/` | Flask app, Plaid client, ingest + marts + forecast + cards, Alembic |
| `frontend/` | Vite + React + Plaid Link |
| `docs/` | Living HTML documentation |
| `docker-compose.yml` | Postgres 16 + API |

## API surface (summary)

- Plaid: link-token, exchange, items, disconnect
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
