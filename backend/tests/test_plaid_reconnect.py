from pathlib import Path
from unittest.mock import MagicMock

from app.extensions import db
from app.models import Account, InvestmentHolding, PlaidItem, RawPayload, Transaction
from app.services import plaid_client
from tests.conftest import make_api_exception, seed_connected_item


def test_update_mode_link_token_omits_products(app_factory, monkeypatch):
    app = app_factory(PLAID_CLIENT_ID="id", PLAID_SECRET="sec")
    captured = {}

    class Fake:
        def link_token_create(self, req):
            captured["req"] = req.to_dict()
            return {"link_token": "link-update-sandbox-xyz"}

    monkeypatch.setattr("app.services.plaid_client.get_plaid_client", lambda: Fake())
    with app.app_context():
        token = plaid_client.create_link_token("1", access_token="access-sandbox-abc")
    assert token == "link-update-sandbox-xyz"
    assert captured["req"]["access_token"] == "access-sandbox-abc"
    assert not captured["req"].get("products")
    assert not captured["req"].get("transactions")


def test_update_mode_link_token_account_selection(app_factory, monkeypatch):
    app = app_factory(PLAID_CLIENT_ID="id", PLAID_SECRET="sec")
    captured = {}

    class Fake:
        def link_token_create(self, req):
            captured["req"] = req.to_dict()
            return {"link_token": "link-update-accounts"}

    monkeypatch.setattr("app.services.plaid_client.get_plaid_client", lambda: Fake())
    with app.app_context():
        plaid_client.create_link_token(
            "1", access_token="access-sandbox-abc", account_selection=True
        )
    assert captured["req"]["update"]["account_selection_enabled"] is True


def test_link_token_update_mode_uses_existing_access_token(db_app, db_client, monkeypatch):
    ids = seed_connected_item(db_app)
    seen = {}

    def fake_create(client_user_id, access_token=None, account_selection=False):
        seen["access_token"] = access_token
        seen["account_selection"] = account_selection
        seen["client_user_id"] = client_user_id
        return "link-update-sandbox-http"

    monkeypatch.setattr(
        "app.blueprints.plaid_routes.plaid_client.create_link_token", fake_create
    )
    res = db_client.post("/api/plaid/link-token", json={"item_id": ids["item_id"]})
    assert res.status_code == 200
    body = res.get_json()
    assert body["link_token"] == "link-update-sandbox-http"
    assert body["update_mode"] is True
    assert seen["access_token"] == "access-sandbox-1"
    assert seen["client_user_id"] == "1"


def test_link_token_update_mode_rejects_other_user_item(db_app, db_client, monkeypatch):
    from app.crypto import encrypt_token
    from app.models import User

    with db_app.app_context():
        db.session.add(User(id=2, email="other@localhost"))
        db.session.commit()
        other = PlaidItem(
            user_id=2,
            plaid_item_id="item-other",
            access_token_encrypted=encrypt_token("access-other"),
            institution_name="Other Bank",
            status="sync_error",
        )
        db.session.add(other)
        db.session.commit()
        other_id = other.id

    monkeypatch.setattr(
        "app.blueprints.plaid_routes.plaid_client.create_link_token",
        lambda *a, **k: "should-not-run",
    )
    res = db_client.post("/api/plaid/link-token", json={"item_id": other_id})
    assert res.status_code == 404


def test_reconnect_preserves_account_and_transaction_ids(db_app, db_client, monkeypatch):
    ids = seed_connected_item(db_app)

    monkeypatch.setattr(
        "app.services.ingest.plaid_client.get_accounts",
        lambda token: {
            "accounts": [
                {
                    "account_id": ids["plaid_account_id"],
                    "name": "Discover it",
                    "mask": "1234",
                    "type": "credit",
                    "subtype": "credit card",
                    "balances": {"current": 80, "iso_currency_code": "USD"},
                }
            ],
            "item": {"item_id": ids["plaid_item_id"], "institution_id": "ins_123"},
        },
    )
    monkeypatch.setattr(
        "app.services.ingest.plaid_client.sync_transactions",
        lambda token, cursor=None: {
            "added": [],
            "modified": [],
            "removed": [],
            "next_cursor": "cursor-1",
            "has_more": False,
        },
    )
    monkeypatch.setattr(
        "app.services.ingest.plaid_client.get_investment_holdings",
        lambda token: {"holdings": [], "securities": []},
    )

    res = db_client.post(f"/api/plaid/items/{ids['item_id']}/reconnect", json={})
    assert res.status_code == 200
    body = res.get_json()
    assert body["reconnected"] is True
    assert body["item"]["id"] == ids["item_id"]
    assert body["item"]["status"] == "active"
    assert body["item"]["error"] is None
    assert body["item"]["plaid_item_id"] == ids["plaid_item_id"]

    with db_app.app_context():
        item = db.session.get(PlaidItem, ids["item_id"])
        account = db.session.get(Account, ids["account_id"])
        txn = db.session.get(Transaction, ids["transaction_id"])
        assert item.status == "active"
        assert item.error_code is None
        assert account is not None
        assert account.plaid_account_id == ids["plaid_account_id"]
        assert txn is not None
        assert txn.plaid_transaction_id == ids["plaid_transaction_id"]


def test_reconnect_does_not_exchange_public_token(db_app, db_client, monkeypatch):
    ids = seed_connected_item(db_app)
    exchange = MagicMock()
    monkeypatch.setattr("app.blueprints.plaid_routes.plaid_client.exchange_public_token", exchange)
    monkeypatch.setattr(
        "app.blueprints.plaid_routes.sync_item",
        lambda item_id: {"item_id": item_id, "accounts": 1},
    )
    res = db_client.post(f"/api/plaid/items/{ids['item_id']}/reconnect")
    assert res.status_code == 200
    exchange.assert_not_called()


def test_exchange_blocks_duplicate_of_item_needing_reconnect(db_app, db_client, monkeypatch):
    ids = seed_connected_item(db_app, institution_id="ins_123", account_mask="1234", account_type="credit")
    exchange = MagicMock()
    monkeypatch.setattr("app.blueprints.plaid_routes.plaid_client.exchange_public_token", exchange)

    res = db_client.post(
        "/api/plaid/exchange",
        json={
            "public_token": "public-sandbox-new",
            "metadata": {
                "institution": {"institution_id": "ins_123", "name": "Discover"},
                "accounts": [{"name": "Discover it", "mask": "1234", "type": "credit"}],
            },
        },
    )
    assert res.status_code == 409
    body = res.get_json()
    assert body["action"] == "reconnect"
    assert body["existing_item"]["id"] == ids["item_id"]
    exchange.assert_not_called()


def test_reconnect_sync_failure_returns_202_not_500(db_app, db_client, monkeypatch):
    ids = seed_connected_item(
        db_app,
        plaid_item_id="item-401k",
        account_plaid_id="inv-1",
        account_name="Principal 401k",
        account_type="investment",
        institution_name="Principal Financial Group",
    )

    monkeypatch.setattr(
        "app.services.ingest.plaid_client.get_accounts",
        lambda token: (_ for _ in ()).throw(
            make_api_exception("INTERNAL_SERVER_ERROR", "plaid blew up", error_type="API_ERROR", status=500)
        ),
    )

    res = db_client.post(f"/api/plaid/items/{ids['item_id']}/reconnect")
    assert res.status_code == 202
    assert res.content_type.startswith("application/json")
    body = res.get_json()
    assert body["reconnected"] is True
    assert "temporary error" in (body["error"] or "").lower()
    assert "HTTPHeaderDict" not in (body["error"] or "")

    with db_app.app_context():
        item = db.session.get(PlaidItem, ids["item_id"])
        assert item.status == "sync_error"
        assert item.error_code == "INTERNAL_SERVER_ERROR"
        payload = (
            RawPayload.query.filter_by(plaid_item_id="item-401k", source="sync_error")
            .order_by(RawPayload.id.desc())
            .first()
        )
        assert payload is not None
        assert "traceback" in payload.payload
        assert payload.payload["error_code"] == "INTERNAL_SERVER_ERROR"


def test_reconnect_commits_repair_before_unhandled_response_error(db_app, db_client, monkeypatch):
    ids = seed_connected_item(db_app)
    monkeypatch.setattr(
        "app.blueprints.plaid_routes.sync_item",
        lambda item_id: {"item_id": item_id, "accounts": 1},
    )

    def boom(_item):
        raise RuntimeError("synthetic reconnect response boom")

    monkeypatch.setattr("app.blueprints.plaid_routes._item_dict", boom)

    res = db_client.post(f"/api/plaid/items/{ids['item_id']}/reconnect")
    assert res.status_code == 500
    assert res.content_type.startswith("application/json")
    body = res.get_json()
    assert body["error"]
    assert "synthetic reconnect response boom" in body["error"]
    assert "<html" not in (res.get_data(as_text=True).lower())

    with db_app.app_context():
        item = db.session.get(PlaidItem, ids["item_id"])
        assert item.status == "active"
        assert item.error_code is None
        row = RawPayload.query.filter_by(source="error").order_by(RawPayload.id.desc()).first()
        assert row is not None
        assert row.plaid_item_id == ids["plaid_item_id"]
        assert "synthetic reconnect response boom" in row.payload["traceback"]
        assert row.payload["path"] == f"/api/plaid/items/{ids['item_id']}/reconnect"


def test_reconnect_investment_only_skips_transactions(db_app, db_client, monkeypatch):
    ids = seed_connected_item(
        db_app,
        plaid_item_id="item-401k-ok",
        account_plaid_id="inv-1",
        account_name="Principal 401k",
        account_mask="0001",
        account_type="investment",
        txn_plaid_id="txn-401k",
        institution_name="Principal Financial Group",
    )

    monkeypatch.setattr(
        "app.services.ingest.plaid_client.get_accounts",
        lambda token: {
            "accounts": [
                {
                    "account_id": "inv-1",
                    "name": "Principal 401k",
                    "mask": "0001",
                    "type": "investment",
                    "subtype": "401k",
                    "persistent_account_id": "persist-401k",
                    "balances": {"current": 50000, "iso_currency_code": "USD"},
                }
            ],
            "item": {"institution_id": "ins_principal"},
        },
    )
    monkeypatch.setattr(
        "app.services.ingest.plaid_client.sync_transactions",
        lambda token, cursor=None: (_ for _ in ()).throw(
            make_api_exception("PRODUCTS_NOT_SUPPORTED", "transactions not enabled")
        ),
    )
    monkeypatch.setattr(
        "app.services.ingest.plaid_client.get_investment_holdings",
        lambda token: {
            "holdings": [
                {
                    "account_id": "inv-1",
                    "security_id": "sec-1",
                    "quantity": 10,
                    "institution_price": 100,
                    "institution_value": 1000,
                    "iso_currency_code": "USD",
                }
            ],
            "securities": [
                {
                    "security_id": "sec-1",
                    "name": "Target Date 2050",
                    "ticker_symbol": "VTTHX",
                    "type": "mutual fund",
                }
            ],
        },
    )

    res = db_client.post(f"/api/plaid/items/{ids['item_id']}/reconnect")
    assert res.status_code == 200, res.get_json()
    body = res.get_json()
    assert body["reconnected"] is True
    assert body["sync"]["transactions"]["skipped"] is True
    assert body["sync"]["holdings"] == 1
    assert body["item"]["status"] == "active"
    assert body["item"]["error"] is None

    with db_app.app_context():
        item = db.session.get(PlaidItem, ids["item_id"])
        account = db.session.get(Account, ids["account_id"])
        holdings = InvestmentHolding.query.filter_by(account_id=account.id).all()
        assert item.status == "active"
        assert item.error_code is None
        assert len(holdings) == 1


def test_unhandled_api_error_returns_json_and_logs_payload(db_app, db_client):
    @db_app.get("/api/plaid/boom-test")
    def boom_test():
        raise RuntimeError("synthetic unhandled boom")

    res = db_client.get("/api/plaid/boom-test")
    assert res.status_code == 500
    assert res.content_type.startswith("application/json")
    body = res.get_json()
    assert "synthetic unhandled boom" in body["error"]
    assert body["error_type"] == "RuntimeError"
    assert "<!doctype" not in res.get_data(as_text=True).lower()

    with db_app.app_context():
        row = RawPayload.query.filter_by(source="error").order_by(RawPayload.id.desc()).first()
        assert row is not None
        assert row.payload["path"] == "/api/plaid/boom-test"
        assert row.payload["method"] == "GET"
        assert "synthetic unhandled boom" in row.payload["traceback"]


def test_entrypoint_gunicorn_captures_logs():
    root = Path(__file__).resolve().parents[2]
    text = (root / "docker" / "entrypoint.sh").read_text(encoding="utf-8")
    assert "--access-logfile -" in text
    assert "--error-logfile -" in text
    assert "--capture-output" in text
