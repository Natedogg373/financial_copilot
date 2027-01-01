from decimal import Decimal

from app.extensions import db
from app.models import Account, InvestmentHolding, PlaidItem, Transaction
from tests.conftest import make_api_exception, seed_connected_item


def test_sync_all_retries_errored_items(db_app, db_client, monkeypatch):
    active = seed_connected_item(
        db_app,
        plaid_item_id="item-active",
        account_plaid_id="acct-active",
        txn_plaid_id="txn-active",
        status="active",
        error=None,
        error_code=None,
        institution_name="CIT Bank",
    )
    errored = seed_connected_item(
        db_app,
        plaid_item_id="item-error",
        account_plaid_id="acct-error",
        txn_plaid_id="txn-error",
        status="sync_error",
        error_code="ITEM_LOGIN_REQUIRED",
        institution_name="Truist",
    )
    disconnected = seed_connected_item(
        db_app,
        plaid_item_id="item-gone",
        account_plaid_id="acct-gone",
        txn_plaid_id="txn-gone",
        status="disconnected",
        error=None,
        error_code=None,
        institution_name="Old Bank",
    )

    called = []

    def fake_sync(item_id):
        called.append(item_id)
        return {"item_id": item_id}

    monkeypatch.setattr("app.blueprints.sync_routes.sync_item", fake_sync)
    res = db_client.post("/api/sync/all")
    assert res.status_code == 200
    assert set(called) == {active["item_id"], errored["item_id"]}
    assert disconnected["item_id"] not in called


def test_failed_sync_rolls_back_partial_writes(db_app, db_client, monkeypatch):
    ids = seed_connected_item(db_app, balance="10.00", status="active", error=None, error_code=None)

    monkeypatch.setattr(
        "app.services.ingest.plaid_client.get_accounts",
        lambda token: {
            "accounts": [
                {
                    "account_id": ids["plaid_account_id"],
                    "name": "Discover it",
                    "mask": "1234",
                    "type": "credit",
                    "balances": {"current": 99, "iso_currency_code": "USD"},
                }
            ],
            "item": {"institution_id": "ins_123"},
        },
    )
    monkeypatch.setattr(
        "app.services.ingest.plaid_client.sync_transactions",
        lambda token, cursor=None: (_ for _ in ()).throw(
            make_api_exception("ITEM_LOGIN_REQUIRED", "the login details of this item have changed")
        ),
    )

    res = db_client.post(f"/api/sync/{ids['item_id']}")
    assert res.status_code == 502
    body = res.get_json()
    assert "Reconnect" in body["error"]
    assert "HTTPHeaderDict" not in body["error"]
    assert body["error_code"] == "ITEM_LOGIN_REQUIRED"

    with db_app.app_context():
        account = db.session.get(Account, ids["account_id"])
        item = db.session.get(PlaidItem, ids["item_id"])
        assert account.current_balance == Decimal("10.00")
        assert item.status == "sync_error"
        assert item.error_code == "ITEM_LOGIN_REQUIRED"
        assert "HTTPHeaderDict" not in (item.error or "")
        assert "sign in again" in (item.error or "").lower()


def test_investment_only_item_syncs_holdings_when_transactions_unsupported(
    db_app, db_client, monkeypatch
):
    ids = seed_connected_item(
        db_app,
        plaid_item_id="item-401k",
        account_plaid_id="inv-1",
        account_name="Principal 401k",
        account_mask="0001",
        account_type="investment",
        txn_plaid_id="txn-401k",
        institution_name="Principal Financial Group",
        status="sync_error",
        error_code="ITEM_LOGIN_REQUIRED",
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

    res = db_client.post(f"/api/sync/{ids['item_id']}")
    assert res.status_code == 200, res.get_json()
    body = res.get_json()
    assert body["transactions"]["skipped"] is True
    assert body["holdings"] == 1

    with db_app.app_context():
        item = db.session.get(PlaidItem, ids["item_id"])
        account = db.session.get(Account, ids["account_id"])
        holdings = InvestmentHolding.query.filter_by(account_id=account.id).all()
        assert item.status == "active"
        assert item.error is None
        assert account.persistent_account_id == "persist-401k"
        assert len(holdings) == 1
        assert holdings[0].institution_value == Decimal("1000")


def test_removed_transactions_accept_object_and_string(db_app, db_client, monkeypatch):
    first = seed_connected_item(
        db_app,
        plaid_item_id="item-rm",
        account_plaid_id="acct-rm",
        txn_plaid_id="txn-keep",
        status="active",
        error=None,
        error_code=None,
    )
    with db_app.app_context():
        extra = Transaction(
            user_id=1,
            account_id=first["account_id"],
            plaid_transaction_id="txn-obj",
            amount=Decimal("5"),
            date=__import__("datetime").date(2026, 7, 1),
            name="Pending A",
            pending=True,
        )
        extra2 = Transaction(
            user_id=1,
            account_id=first["account_id"],
            plaid_transaction_id="txn-str",
            amount=Decimal("6"),
            date=__import__("datetime").date(2026, 7, 2),
            name="Pending B",
            pending=True,
        )
        db.session.add_all([extra, extra2])
        db.session.commit()

    monkeypatch.setattr(
        "app.services.ingest.plaid_client.get_accounts",
        lambda token: {
            "accounts": [
                {
                    "account_id": "acct-rm",
                    "name": "Checking",
                    "mask": "1234",
                    "type": "depository",
                    "balances": {"current": 20, "iso_currency_code": "USD"},
                }
            ],
            "item": {},
        },
    )
    monkeypatch.setattr(
        "app.services.ingest.plaid_client.sync_transactions",
        lambda token, cursor=None: {
            "added": [],
            "modified": [],
            "removed": [{"transaction_id": "txn-obj"}, "txn-str"],
            "next_cursor": "c2",
            "has_more": False,
        },
    )
    monkeypatch.setattr(
        "app.services.ingest.plaid_client.get_investment_holdings",
        lambda token: {"holdings": [], "securities": []},
    )

    res = db_client.post(f"/api/sync/{first['item_id']}")
    assert res.status_code == 200
    assert res.get_json()["transactions"]["removed"] == 2

    with db_app.app_context():
        assert Transaction.query.filter_by(plaid_transaction_id="txn-obj").first() is None
        assert Transaction.query.filter_by(plaid_transaction_id="txn-str").first() is None
        assert Transaction.query.filter_by(plaid_transaction_id="txn-keep").first() is not None


def test_list_items_humanizes_legacy_http_dump(db_app, db_client):
    dump = (
        "Status Code: 400 Reason: Bad Request HTTP response headers: HTTPHeaderDict("
        "{'Server': 'nginx'}) HTTP response body: { \"error_code\": \"ITEM_LOGIN_REQUIRED\", "
        "\"error_message\": \"the login details of this item have changed\" }"
    )
    ids = seed_connected_item(db_app, error=dump, error_code=None)
    res = db_client.get("/api/plaid/items")
    assert res.status_code == 200
    items = res.get_json()["items"]
    row = next(i for i in items if i["id"] == ids["item_id"])
    assert row["needs_reconnect"] is True
    assert "HTTPHeaderDict" not in (row["error"] or "")
    assert "Reconnect" in row["error"]
