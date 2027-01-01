# Alembic migrations

Revisions live in `versions/`. Do not edit a revision that may already have run on another machine — add a new one instead.

```bash
cd backend
alembic revision -m "describe the change"
alembic upgrade head
```

The API container runs `alembic upgrade head` on boot (app role, typically `copilot`).

## New schemas and `fc_bot`

`fc_bot` is an optional production role used by the assistant. It must be able to `SELECT`/`INSERT`/`UPDATE`/`DELETE` on app tables, but **must not** receive `CREATE` (DDL stays with the app role).

Any migration that **creates a new schema** must call `grant_fc_bot("<schema>")` after `CREATE SCHEMA` (and `revoke_fc_bot` on downgrade):

```python
from app.alembic_helpers import grant_fc_bot, revoke_fc_bot

def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS example")
    grant_fc_bot("example")

def downgrade() -> None:
    revoke_fc_bot("example")
    op.execute("DROP SCHEMA IF EXISTS example CASCADE")
```

The helper wraps grants in `DO $$ … IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fc_bot')` and uses `current_user` for `ALTER DEFAULT PRIVILEGES` (do not hardcode `copilot`). It is a **no-op** on sqlite and on Postgres databases that have no `fc_bot` role.

Tax tables were granted in `011_fc_bot_tax_grants`. Older schemas (`raw`, `core`, `mart`, `forecast`) predate the helper; do not rewrite those revisions.
