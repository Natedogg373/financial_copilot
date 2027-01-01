import importlib.util
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext

from app.alembic_helpers import (
    grant_fc_bot,
    grant_fc_bot_sql,
    revoke_fc_bot,
    revoke_fc_bot_sql,
)


def _load_revision(filename: str, module_name: str):
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / filename
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_grant_sql_guards_fc_bot_uses_current_user_and_skips_create():
    sql = grant_fc_bot_sql("tax")
    assert "pg_roles" in sql
    assert "rolname = 'fc_bot'" in sql
    assert "GRANT USAGE ON SCHEMA tax TO fc_bot" in sql
    assert "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA tax TO fc_bot" in sql
    assert "GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA tax TO fc_bot" in sql
    assert "ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA tax GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO fc_bot" in sql
    assert "ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA tax GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO fc_bot" in sql
    assert "current_user" in sql
    assert "copilot" not in sql
    assert "GRANT CREATE" not in sql
    assert "CREATE ON SCHEMA" not in sql


def test_revoke_sql_mirrors_grants():
    sql = revoke_fc_bot_sql("tax")
    assert "pg_roles" in sql
    assert "REVOKE USAGE ON SCHEMA tax FROM fc_bot" in sql
    assert "REVOKE SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA tax FROM fc_bot" in sql
    assert "REVOKE USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA tax FROM fc_bot" in sql
    assert "current_user" in sql
    assert "copilot" not in sql


def test_grant_fc_bot_rejects_unsafe_schema_names():
    try:
        grant_fc_bot_sql("tax; DROP SCHEMA public")
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_grant_and_revoke_are_noop_without_fc_bot_on_sqlite(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/fcbot.db")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            grant_fc_bot("tax")
            revoke_fc_bot("tax")
        assert "users" in inspect(conn).get_table_names()


def test_011_upgrade_downgrade_is_noop_on_sqlite_without_fc_bot(tmp_path):
    rev009 = _load_revision("009_tax_schema.py", "rev_009_tax_schema")
    rev010 = _load_revision("010_tax_polish.py", "rev_010_tax_polish")
    rev011 = _load_revision("011_fc_bot_tax_grants.py", "rev_011_fc_bot_tax_grants")
    engine = create_engine(f"sqlite:///{tmp_path}/tax_grants.db")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            rev009.upgrade()
            rev010.upgrade()
            rev011.upgrade()
            tables = inspect(conn).get_table_names()
            for name in ("tax_years", "tax_documents", "tax_items", "tax_iso_exercises"):
                assert name in tables
            rev011.downgrade()
            for name in ("tax_years", "tax_documents", "tax_items", "tax_iso_exercises"):
                assert name in inspect(conn).get_table_names()
            rev010.downgrade()
            rev009.downgrade()
            assert "tax_years" not in inspect(conn).get_table_names()
            assert "users" in inspect(conn).get_table_names()
