from unittest.mock import MagicMock

from app.extensions import db
from app.models import Account, PlaidItem, Transaction
from app.services import plaid_client
from tests.conftest import seed_connected_item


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
