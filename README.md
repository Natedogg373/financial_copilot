# Financial Copilot

Personal finance app: **Plaid Link → Postgres → Flask API → React UI** with three tabs —

- **Home** — link institutions, sync accounts/transactions, inspect balances
- **Future** — project spend, income, liquid cash, and retirement
- **Card optimizer** — rank catalog cards against your spend and wallet

Start in **Plaid sandbox**, then flip env vars to development/production when you are ready to link real institutions.

## Documentation

Open [`docs/index.html`](docs/index.html) in a browser. Docs are written **high-level first**, with “Dig deeper” sections and feature pages so you can go one level at a time:

| Start here | Then dig in |
|------------|-------------|
| [Overview](docs/index.html) | [Architecture](docs/architecture.html) · [Data model](docs/data-model.html) · [API](docs/api.html) |
| [Setup](docs/setup.html) | [Sandbox → prod](docs/sandbox-to-prod.html) |
| [Card optimizer](docs/card-optimizer.html) | Prefill API + browser ranking |
| [Future / forecast](docs/future-forecast.html) | Assumptions, insertions, retirement |

## Quick start

### 1. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and set:

- `PLAID_CLIENT_ID` / `PLAID_SECRET` (sandbox keys from [Plaid Dashboard](https://dashboard.plaid.com/developers/keys))
- `PLAID_ENV=sandbox`
- Optional but recommended:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Paste the output into `TOKEN_ENCRYPTION_KEY`.

### 2. Start Postgres + API

**Option A — Docker Compose** (if Docker Desktop is running):

```bash
docker compose up --build
```

**Option B — Local Homebrew Postgres + Flask** (what works without Docker):

```bash
# once: create role/db if needed
createuser -h localhost copilot || true
createdb -h localhost -O copilot financial_copilot || true
psql -h localhost -d postgres -c "ALTER USER copilot WITH PASSWORD 'copilot';" || true

./scripts/dev-api.sh
```

- API: http://localhost:5001  
- Health: http://localhost:5001/api/health  
- Docs: open [`docs/index.html`](docs/index.html) in a browser (standalone; not served by the app)

Migrations run on API boot (Compose) or via `alembic upgrade head` / the dev script.

### 3. Start the UI

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 — click **Connect institution** and use Plaid sandbox login (`user_good` / `pass_good`).

## Project layout

| Path | Purpose |
|------|---------|
| `backend/` | Flask app, Plaid client, ingest + marts + forecast + cards, Alembic |
| `frontend/` | Vite + React + Plaid Link (Home / Future / Card optimizer) |
| `docs/` | Living HTML documentation (progressive detail) |
| `docker-compose.yml` | Postgres 16 + API |

## API surface (summary)

- Plaid: link-token, exchange, items, disconnect
- Sync: item / all / marts / webhook
- Reads: accounts, transactions, holdings, marts
- Forecast: chart, assumptions, retirement, insertions
- Cards: spend-profile, wallet-suggestions

See [docs/api.html](docs/api.html) for details.

## Sandbox → production

1. Put live keys in `.env`
2. Set `PLAID_ENV=production` (or `development`)
3. Restart API and **re-Link** real institutions (sandbox items do not carry over)

## Notes

- Single personal user for now (`DEFAULT_USER_ID`); schema is still keyed by `user_id`.
- Plaid access tokens are encrypted at rest with Fernet.
- Free Plaid tiers often limit linked Items (e.g. 10) — iterate in sandbox first.
- Card catalog fees/bonuses are estimates for prototyping, not financial advice.
