import json
import os
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool

# Ensure create_app does not load a developer's real .env secrets into tests.
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production")
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://copilot:copilot@localhost:5432/financial_copilot",
)
os.environ["APP_PASSWORD"] = ""
os.environ["STATIC_FOLDER"] = ""


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@pytest.fixture
def app_factory(tmp_path):
    """Build a Flask app with an isolated config object."""

    def _make(**overrides):
        from app import create_app
        from app.config import Config

        class TestConfig(Config):
            TESTING = True
            SECRET_KEY = "test-secret-key-not-for-production"
            APP_PASSWORD = ""
            STATIC_FOLDER = ""
            BASE_PATH = ""
            # Avoid real DB work in gate unit tests; health tests mock the session.
            SQLALCHEMY_DATABASE_URI = "sqlite+pysqlite:///:memory:"

        for key, value in overrides.items():
            setattr(TestConfig, key, value)

        application = create_app(TestConfig)
        application.config["_DEFAULT_USER_READY"] = True
        return application

    return _make


@pytest.fixture
def client(app_factory):
    application = app_factory()
    return application.test_client()


@pytest.fixture
def db_app(app_factory, monkeypatch):
    """Flask app with sqlite schemas flattened and core tables created."""
    monkeypatch.setattr("app.services.ingest.refresh_marts_for_user", lambda uid: {"ok": True})
    monkeypatch.setattr("app.services.disconnect.refresh_marts_for_user", lambda uid: {"ok": True})

    application = app_factory(
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        SQLALCHEMY_ENGINE_OPTIONS={
            "connect_args": {"check_same_thread": False},
            "poolclass": StaticPool,
            "execution_options": {
                "schema_translate_map": {
                    "raw": None,
                    "core": None,
                    "mart": None,
                    "forecast": None,
                    "tax": None,
                }
            },
        },
        PLAID_CLIENT_ID="test-client",
        PLAID_SECRET="test-secret",
        PLAID_ENV="sandbox",
        TOKEN_ENCRYPTION_KEY="",
    )
    from app.extensions import db
    from app.services.bootstrap import ensure_default_user

    with application.app_context():
        db.create_all()
        ensure_default_user()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def db_client(db_app):
    return db_app.test_client()


def make_api_exception(error_code, error_message="boom", error_type="ITEM_ERROR", status=400):
    from plaid.exceptions import ApiException

    body = json.dumps(
        {
            "error_code": error_code,
            "error_message": error_message,
            "error_type": error_type,
            "display_message": None,
            "request_id": "req-test",
            "documentation_url": f"https://plaid.com/docs/errors/item/#{error_code.lower()}",
        }
    )
    exc = ApiException(status=status, reason="Bad Request")
    exc.body = body
    exc.headers = {"Content-Type": "application/json"}
    return exc


def seed_connected_item(
    app,
    *,
    plaid_item_id="item-sandbox-1",
    access_token="access-sandbox-1",
    institution_id="ins_123",
    institution_name="Discover",
    status="sync_error",
    error=None,
    error_code="ITEM_LOGIN_REQUIRED",
    account_plaid_id="acct-1",
    account_name="Discover it",
    account_mask="1234",
    account_type="credit",
    txn_plaid_id="txn-1",
    balance="100.00",
):
    from app.crypto import encrypt_token
    from app.extensions import db
    from app.models import Account, PlaidItem, Transaction

    with app.app_context():
        item = PlaidItem(
            user_id=1,
            plaid_item_id=plaid_item_id,
            access_token_encrypted=encrypt_token(access_token),
            institution_id=institution_id,
            institution_name=institution_name,
            products=["transactions"],
            status=status,
            error=error,
            error_code=error_code,
        )
        db.session.add(item)
        db.session.flush()
        account = Account(
            user_id=1,
            item_id=item.id,
            plaid_account_id=account_plaid_id,
            name=account_name,
            mask=account_mask,
            type=account_type,
            currency="USD",
            current_balance=Decimal(balance),
            is_active=True,
        )
        db.session.add(account)
        db.session.flush()
        txn = Transaction(
            user_id=1,
            account_id=account.id,
            plaid_transaction_id=txn_plaid_id,
            amount=Decimal("12.34"),
            date=date(2026, 8, 1),
            name="Coffee",
            pending=False,
        )
        db.session.add(txn)
        db.session.commit()
        return {
            "item_id": item.id,
            "account_id": account.id,
            "transaction_id": txn.id,
            "plaid_item_id": plaid_item_id,
            "plaid_account_id": account_plaid_id,
            "plaid_transaction_id": txn_plaid_id,
        }
