# Security

## Local single-user only

This app is designed to run on **your machine** (`localhost`). The API has **no authentication**: any process that can reach it can read and mutate your financial data under the default user.

**Do not** expose the API or Postgres to the public internet, a shared LAN, or a cloud host without adding real auth and hardening first.

## Secrets

Keep these out of git and issue trackers:

| Variable | Purpose |
|----------|---------|
| `PLAID_CLIENT_ID` / `PLAID_SECRET` | Plaid API credentials (bring your own) |
| `SECRET_KEY` | Flask signing / fallback crypto material |
| `TOKEN_ENCRYPTION_KEY` | Fernet key for Plaid access tokens at rest |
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
