"""Shared Alembic helpers.

Any migration that creates a new schema must call ``grant_fc_bot(schema)`` after
``CREATE SCHEMA`` so the ``fc_bot`` role can read/write app tables. Do not grant
CREATE — the app role (typically ``copilot``, via ``current_user``) keeps DDL.
The grant is a no-op when ``fc_bot`` does not exist (fresh local DBs, sqlite tests).
"""

from __future__ import annotations

import re

from alembic import op

_IDENT = re.compile(r"[a-z_][a-z0-9_]*")


def _ident(name: str) -> str:
    name = (name or "").strip()
    if not _IDENT.fullmatch(name):
        raise ValueError(f"invalid SQL identifier: {name!r}")
    return name


def _sqlite() -> bool:
    return op.get_bind().dialect.name == "sqlite"


def grant_fc_bot_sql(schema: str) -> str:
    schema = _ident(schema)
    return f"""
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fc_bot') THEN
    GRANT USAGE ON SCHEMA {schema} TO fc_bot;
    GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA {schema} TO fc_bot;
    GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA {schema} TO fc_bot;
    EXECUTE format(
      'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA {schema} GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO fc_bot',
      current_user
    );
    EXECUTE format(
      'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA {schema} GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO fc_bot',
      current_user
    );
  END IF;
END
$$;
""".strip()


def revoke_fc_bot_sql(schema: str) -> str:
    schema = _ident(schema)
    return f"""
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fc_bot') THEN
    REVOKE USAGE ON SCHEMA {schema} FROM fc_bot;
    REVOKE SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA {schema} FROM fc_bot;
    REVOKE USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA {schema} FROM fc_bot;
    EXECUTE format(
      'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA {schema} REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM fc_bot',
      current_user
    );
    EXECUTE format(
      'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA {schema} REVOKE USAGE, SELECT, UPDATE ON SEQUENCES FROM fc_bot',
      current_user
    );
  END IF;
END
$$;
""".strip()


def grant_fc_bot(schema: str) -> None:
    """Grant DML on ``schema`` to ``fc_bot`` if that role exists. No CREATE."""
    if _sqlite():
        return
    op.execute(grant_fc_bot_sql(schema))


def revoke_fc_bot(schema: str) -> None:
    """Undo ``grant_fc_bot``. No-op when ``fc_bot`` is missing."""
    if _sqlite():
        return
    op.execute(revoke_fc_bot_sql(schema))
