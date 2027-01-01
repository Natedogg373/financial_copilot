# Security

## Local single-user / self-hosted

Local docker-compose is designed for **your machine** (`localhost`) with **no login**: any process that can reach the API can read and mutate data under the default user.

For a **self-hosted** single-container deploy (e.g. Coolify on a private tailnet), set `APP_PASSWORD` so a shared password gate protects the SPA, static assets, and `/api/*`. `GET /health` stays open for probes (and `GET {BASE_PATH}/health` when `BASE_PATH` is set). This is a **shared password**, not per-user accounts — still keep the instance off the public internet when you can. When serving at a subpath, Plaid Link `redirect_uri` and the webhook URL must be allow-listed in the Plaid dashboard for the prefixed origin.

**Do not** expose Postgres publicly. Prefer private networking even when `APP_PASSWORD` is set.

## Secrets

Keep these out of git and issue trackers:

| Variable | Purpose |
|----------|---------|
| `PLAID_CLIENT_ID` / `PLAID_SECRET` | Plaid API credentials (bring your own) |
| `SECRET_KEY` | Flask signing / session cookies / fallback crypto |
| `TOKEN_ENCRYPTION_KEY` | Fernet key for Plaid access tokens at rest |
| `APP_PASSWORD` | Optional shared password for self-hosted gate |
| `POSTGRES_PASSWORD` / `DATABASE_URL` | Database credentials |

`.env` is gitignored. Copy from `.env.example` and fill in locally.

Generate a Fernet key:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Changing `TOKEN_ENCRYPTION_KEY` after linking institutions will make existing encrypted access tokens unreadable until you re-link (or migrate keys carefully).

## Reporting a vulnerability

If you find a security issue in this repository:

1. **Do not** open a public GitHub issue with secrets, tokens, or personal financial data.
2. Email or message the maintainer privately with steps to reproduce.
3. If credentials were exposed, rotate them in the Plaid Dashboard (and regenerate `SECRET_KEY` / `TOKEN_ENCRYPTION_KEY` as needed) before discussing details publicly.
