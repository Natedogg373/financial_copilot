# Financial Copilot

Personal financial data backbone: **Plaid Link → Postgres (`raw` / `core` / `mart`) → Flask API → React UI**.

Start in **Plaid sandbox**, then flip env vars to development/production when you are ready to link real institutions.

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
| `backend/` | Flask app, Plaid client, ingest + mart refresh, Alembic |
| `frontend/` | Vite + React + Plaid Link |
| `docs/` | Living HTML documentation |
| `docker-compose.yml` | Postgres 16 + API |

## API surface (initial)

- `POST /api/plaid/link-token`
- `POST /api/plaid/exchange`
- `GET /api/plaid/items`
- `POST /api/sync/{item_id}` · `POST /api/sync/all` · `POST /api/sync/marts`
- `GET /api/accounts` · `GET /api/transactions` · `GET /api/holdings`
- `GET /api/mart/net-worth` · `/spending` · `/cashflow` · `/balances`

See [docs/api.html](docs/api.html) for details.

## Sandbox → production

1. Put live keys in `.env`
2. Set `PLAID_ENV=production` (or `development`)
3. Restart API and **re-Link** real institutions (sandbox items do not carry over)

## Notes

- Single personal user for now (`DEFAULT_USER_ID`); schema is still keyed by `user_id`.
- Plaid access tokens are encrypted at rest with Fernet.
- Free Plaid tiers often limit linked Items (e.g. 10) — iterate in sandbox first.
