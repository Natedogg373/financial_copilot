from app.extensions import db
from app.models import Account, PlaidItem, Transaction
from tests.conftest import seed_connected_item


def test_soft_disconnect_keeps_accounts_and_transactions(db_app, db_client, monkeypatch):
    ids = seed_connected_item(db_app, status="active", error=None, error_code=None)
    monkeypatch.setattr(
        "app.services.disconnect.plaid_client.remove_item", lambda token: {"removed": True}
    )

    res = db_client.delete(f"/api/plaid/items/{ids['item_id']}")
    assert res.status_code == 200
    body = res.get_json()
    assert body["disconnected"] is True
    assert body["purged"] is False
    assert body["history_kept"] is True
    assert body["transactions_kept"] == 1

    with db_app.app_context():
        item = db.session.get(PlaidItem, ids["item_id"])
        account = db.session.get(Account, ids["account_id"])
        txn = db.session.get(Transaction, ids["transaction_id"])
        assert item is not None
        assert item.status == "disconnected"
        assert account is not None
        assert account.is_active is False
        assert txn is not None
        assert txn.plaid_transaction_id == ids["plaid_transaction_id"]


def test_soft_disconnect_keeps_history_when_plaid_remove_fails(db_app, db_client, monkeypatch):
    ids = seed_connected_item(db_app, status="active", error=None, error_code=None)

    def boom(_token):
        raise RuntimeError("plaid unavailable")

    monkeypatch.setattr("app.services.disconnect.plaid_client.remove_item", boom)
    res = db_client.delete(f"/api/plaid/items/{ids['item_id']}")
    assert res.status_code == 207
    body = res.get_json()
    assert body["history_kept"] is True
    assert body["plaid_removed"] is False

    with db_app.app_context():
        assert db.session.get(Transaction, ids["transaction_id"]) is not None
        assert db.session.get(PlaidItem, ids["item_id"]).status == "disconnected"


def test_purge_does_not_delete_local_data_when_plaid_fails(db_app, db_client, monkeypatch):
    ids = seed_connected_item(db_app, status="active", error=None, error_code=None)

    def boom(_token):
        raise RuntimeError("plaid unavailable")

    monkeypatch.setattr("app.services.disconnect.plaid_client.remove_item", boom)
    res = db_client.delete(f"/api/plaid/items/{ids['item_id']}?purge=true")
    assert res.status_code == 409
    body = res.get_json()
    assert body["purged"] is False
    assert body["history_kept"] is True
    assert "not deleted" in body["error"]

    with db_app.app_context():
        assert db.session.get(PlaidItem, ids["item_id"]) is not None
        assert db.session.get(Transaction, ids["transaction_id"]) is not None


def test_purge_deletes_local_data_after_plaid_remove(db_app, db_client, monkeypatch):
    ids = seed_connected_item(db_app, status="disconnected", error=None, error_code=None)
    monkeypatch.setattr(
        "app.services.disconnect.plaid_client.remove_item", lambda token: {"removed": True}
    )
    res = db_client.delete(f"/api/plaid/items/{ids['item_id']}?purge=true")
    assert res.status_code == 200
    assert res.get_json()["purged"] is True

    with db_app.app_context():
        assert db.session.get(PlaidItem, ids["item_id"]) is None
        assert db.session.get(Account, ids["account_id"]) is None
        assert db.session.get(Transaction, ids["transaction_id"]) is None
