# Changelog

All notable changes to this project will be documented here.

Format based on [Keep a Changelog](https://keepachangelog.com/). Versioning follows [SemVer](https://semver.org/) once a public release is tagged.

## [Unreleased]

### Added

- **BASE_PATH** (`/money`) so the app can live behind a prefix-passing proxy. Session cookie `fc_session` is scoped to the prefix; Plaid redirect/webhook URLs use the forwarded host. The same Vite bundle works at `/` and `/money/` via `window.__BASE_PATH__`. **← Portfolio** points at same-origin `/`.
- Phone/web layout: no horizontal page overflow at 320–430px or 1280px under `/money`; 44px tap targets; `viewport-fit=cover` and safe-area insets for standalone iPhone. Playwright overflow test: `tests/test_mobile_overflow.py`.
- Alembic `011_fc_bot_tax_grants`: if the `fc_bot` role exists, grant DML (not `CREATE`) on schema `tax`, including default privileges for the app role (`current_user`). No-op on fresh DBs without `fc_bot`. Helper `grant_fc_bot(schema)` must be called from any future schema-creating migration.
- **Taxes** tab: prep the current filing year (forms checklist, readiness, ISO/AMT bargain table, open questions) and a quiet archive of prior years. Files live in Postgres `tax` (`bytea`, 25 MB cap, sha256) so nightly DB backups cover them. UI is read-first; the assistant writes via `/api/tax/*` behind the app-password session.
- Future **Net worth** forecast: stacked cash + taxable brokerage + retirement + illiquid − liabilities, starting at today’s Home net worth. Illiquid (and liabilities) stay at the latest mark unless you set growth; brokerage defaults to the same 9% S&P-style assumption as retirement. Overrides live on `forecast.category_assumptions` as `nw:brokerage`, `nw:illiquid`, `nw:liabilities`.
- Home **Asset and Liability Breakdown** uses horizontal bars (hover for account, institution, amount, %) with a collapsed account-details list. Investment and retirement accounts expand to per-holding ticker/name, quantity, value, and %. Illiquid stays collapsed by default with its total in the header (still in net worth); grant/lot/valuation editors are off the normal view, with a small Add illiquid asset entry point.
- Persistent app header with a top-left **← Portfolio** link (same tab → `/` on this origin), in-app section navigation with an active `aria-current="page"` state, a compact phone menu, and the same Portfolio link on the `APP_PASSWORD` login page
- Shared spend classifier (`app.services.classify`) used by Budget, forecast category history, and `mart.spending_by_category_monthly`. Each transaction is included in exactly one category or excluded with a reason. Per-user merchant rules (`core.merchant_category_rules`) and per-transaction overrides (`core.transaction_category_overrides`) sit outside Plaid columns so sync never wipes them; pending→posted carry uses `pending_transaction_id` plus a fingerprint. Budget UI can recategorize one charge or apply a merchant rule. Default rules are seeded per user (Nespresso → Groceries, Costco Gas / Tesla → Transportation, Total Wine / Uptown Liquors → General, etc.).
- Home **Illiquid** section for manual assets Plaid cannot see (`core.illiquid_assets`, `illiquid_valuations`, `illiquid_lots`). Kinds: private equity, real estate, other. **Only held/exercised lots × FMV (or a lump-sum mark) count** in the Illiquid total and net worth. Option `equity_grants` stay for expiration tracking and contribute $0.
- Home breakdown for cash, investments, retirement, illiquid, and liabilities (account + institution, amount and %).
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

- Tax year `status=unknown` (`not_tracked` accepted as an alias). Prep layout is only the calendar filing year, or the latest year still marked `preparing`; older unknown years use the archive layout. Document `kind` (`form` | `supporting` | `filing_confirmation`) so readiness counts tax forms only. `tax_years.refund_or_owed_confirmed` (default true) surfaces unconfirmed amounts as “likely” in the UI. Resolved `tax_items` sit in a collapsed Resolved group instead of “What matters this year”.

### Fixed

- Tax document POST/PATCH reads multipart form fields even when there is no `file` part (previously fell through to an empty JSON body and returned `form_type is required`).
- Unhandled API errors return JSON (not Werkzeug HTML) and persist a traceback on `raw.payloads` (`source = 'error'`). Plaid reconnect still marks the Item repaired before the follow-up sync; a sync failure is a 202 with a friendly message instead of a 500. Gunicorn now logs access/error to stdout (`--access-logfile - --error-logfile - --capture-output`).
- `POST /api/sync/all` retries `sync_error` items instead of only `active`
- Failed sync rolls back partial core writes, then records a friendly error
- Investment-only Items (e.g. a 401k) continue to holdings when `transactions/sync` is not supported
- `transactions/sync` `removed` entries accepted as objects or bare ids
- Live net worth / today's balances ignore inactive (soft-disconnected) accounts
- Hidden accounts and unconfirmed duplicate copies are excluded from net worth, section breakdowns, spending, and cashflow marts; sync can still update their balances without un-hiding them
- Budget / forecast category mix / spending marts no longer let store-name hints override `TRANSPORTATION_GAS` (Costco Gas stays Transportation). Transfers and card payments are excluded from itemized spend; forecast still uses depository card payments for the holistic historical spend total only. `GET /api/mart/cashflow` is labeled gross cash flow.
