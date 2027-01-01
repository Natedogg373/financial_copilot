from decimal import Decimal

from app.extensions import db
from app.models import Account, CashflowMonthly, SpendingByCategoryMonthly
from app.services.account_buckets import home_section, is_counted
from app.services.duplicates import flag_duplicate_accounts, names_similar
from app.services.home import build_overview, build_pie
from app.services.mart_refresh import refresh_marts_for_user
from tests.conftest import seed_connected_item


def test_names_similar_matches_near_copies():
    assert names_similar("Quicksilver", "Quicksilver Card")
    assert names_similar("SavorOne Rewards", "SavorOne")
    assert not names_similar("Quicksilver", "Venture X")


def test_flag_newer_copy_on_different_item(db_app):
    original = seed_connected_item(
        db_app,
        plaid_item_id="item-c1",
        account_plaid_id="acct-c1",
        txn_plaid_id="txn-c1",
        institution_name="Capital One",
        account_name="Quicksilver",
        account_mask="1234",
        account_type="credit",
        status="active",
        error=None,
        error_code=None,
    )
    copy = seed_connected_item(
        db_app,
        plaid_item_id="item-disc",
        account_plaid_id="acct-disc-copy",
        txn_plaid_id="txn-disc-copy",
        institution_name="Discover",
        account_name="Quicksilver Card",
        account_mask="1234",
        account_type="credit",
        status="active",
        error=None,
        error_code=None,
    )
    with db_app.app_context():
        flagged = flag_duplicate_accounts(1)
        assert flagged
        newer = db.session.get(Account, copy["account_id"])
        older = db.session.get(Account, original["account_id"])
        assert newer.suspected_duplicate_of_id == older.id
        assert newer.is_hidden is False
        assert is_counted(newer) is False
        assert is_counted(older) is True


def test_keep_duplicate_not_overwritten(db_app):
    original = seed_connected_item(
        db_app,
        plaid_item_id="item-a",
        account_plaid_id="acct-a",
        txn_plaid_id="txn-a",
        institution_name="Capital One",
        account_name="Savor",
        account_mask="9999",
        account_type="credit",
        status="active",
        error=None,
        error_code=None,
    )
    copy = seed_connected_item(
        db_app,
        plaid_item_id="item-b",
        account_plaid_id="acct-b",
        txn_plaid_id="txn-b",
        institution_name="Discover",
        account_name="Savor",
        account_mask="9999",
        account_type="credit",
        status="active",
        error=None,
        error_code=None,
    )
    with db_app.app_context():
        newer = db.session.get(Account, copy["account_id"])
        newer.keep_duplicate = True
        db.session.commit()
        flag_duplicate_accounts(1)
        newer = db.session.get(Account, copy["account_id"])
        assert newer.keep_duplicate is True
        assert newer.suspected_duplicate_of_id is None
        assert is_counted(newer) is True
        assert original["account_id"] != copy["account_id"]


def test_same_item_not_flagged_as_duplicate(db_app):
    first = seed_connected_item(
        db_app,
        plaid_item_id="item-one",
        account_plaid_id="acct-one",
        txn_plaid_id="txn-one",
        institution_name="Truist",
        account_name="Checking",
        account_mask="0001",
        account_type="depository",
        status="active",
        error=None,
        error_code=None,
    )
    with db_app.app_context():
        extra = Account(
            user_id=1,
            item_id=first["item_id"],
            plaid_account_id="acct-one-b",
            name="Checking",
            mask="0001",
            type="depository",
            currency="USD",
            current_balance=Decimal("5"),
            is_active=True,
        )
        db.session.add(extra)
        db.session.commit()
        flagged = flag_duplicate_accounts(1)
        assert flagged == []
        extra = Account.query.filter_by(plaid_account_id="acct-one-b").one()
        assert extra.suspected_duplicate_of_id is None


def test_hidden_survives_sync(db_app, db_client, monkeypatch):
    ids = seed_connected_item(
        db_app,
        status="active",
        error=None,
        error_code=None,
        account_name="Venture",
        account_mask="4321",
        account_type="credit",
        balance="80.00",
    )
    with db_app.app_context():
        acct = db.session.get(Account, ids["account_id"])
        acct.is_hidden = True
        acct.keep_duplicate = True
        db.session.commit()

    monkeypatch.setattr(
        "app.services.ingest.plaid_client.get_accounts",
        lambda token: {
            "accounts": [
                {
                    "account_id": ids["plaid_account_id"],
                    "name": "Venture",
                    "mask": "4321",
                    "type": "credit",
                    "balances": {"current": 90, "iso_currency_code": "USD"},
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
            "removed": [],
            "next_cursor": "c9",
            "has_more": False,
        },
    )
    monkeypatch.setattr(
        "app.services.ingest.plaid_client.get_investment_holdings",
        lambda token: {"holdings": [], "securities": []},
    )

    res = db_client.post(f"/api/sync/{ids['item_id']}")
    assert res.status_code == 200, res.get_json()
    with db_app.app_context():
        acct = db.session.get(Account, ids["account_id"])
        assert acct.is_hidden is True
        assert acct.keep_duplicate is True
        assert acct.current_balance == Decimal("90")
        assert is_counted(acct) is False


def test_hidden_and_suspected_excluded_from_pies_and_marts(db_app, db_client):
    checking = seed_connected_item(
        db_app,
        plaid_item_id="item-check",
        account_plaid_id="acct-check",
        txn_plaid_id="txn-check",
        institution_name="CIT Bank",
        account_name="Checking",
        account_mask="1111",
        account_type="depository",
        balance="500.00",
        status="active",
        error=None,
        error_code=None,
    )
    hidden = seed_connected_item(
        db_app,
        plaid_item_id="item-hide",
        account_plaid_id="acct-hide",
        txn_plaid_id="txn-hide",
        institution_name="Old Bank",
        account_name="Hidden checking",
        account_mask="2222",
        account_type="depository",
        balance="999.00",
        status="active",
        error=None,
        error_code=None,
    )
    cap = seed_connected_item(
        db_app,
        plaid_item_id="item-cap",
        account_plaid_id="acct-cap",
        txn_plaid_id="txn-cap",
        institution_name="Capital One",
        account_name="Quicksilver",
        account_mask="1234",
        account_type="credit",
        balance="40.00",
        status="active",
        error=None,
        error_code=None,
    )
    dup = seed_connected_item(
        db_app,
        plaid_item_id="item-dup",
        account_plaid_id="acct-dup",
        txn_plaid_id="txn-dup",
        institution_name="Discover",
        account_name="Quicksilver",
        account_mask="1234",
        account_type="credit",
        balance="40.00",
        status="active",
        error=None,
        error_code=None,
    )
    with db_app.app_context():
        db.session.get(Account, hidden["account_id"]).is_hidden = True
        db.session.commit()
        flag_duplicate_accounts(1)
        refresh_marts_for_user(1)
        overview = build_overview(1)
        assert overview["net_worth"]["cash"] == 500.0
        assert overview["net_worth"]["liabilities"] == 40.0
        assert overview["net_worth"]["net_worth"] == 460.0
        cash_ids = {s["id"] for s in overview["sections"]["cash"]["slices"]}
        assert checking["account_id"] in cash_ids
        assert hidden["account_id"] not in cash_ids
        liab_ids = {s["id"] for s in overview["sections"]["liabilities"]["slices"]}
        assert cap["account_id"] in liab_ids
        assert dup["account_id"] not in liab_ids
        assert overview["duplicates"]
        db.session.get(Account, dup["account_id"]).is_hidden = True
        db.session.commit()
        hidden_dup_overview = build_overview(1)
        assert hidden_dup_overview["duplicates"] == []
        db.session.get(Account, dup["account_id"]).is_hidden = False
        db.session.commit()
        spend = SpendingByCategoryMonthly.query.filter_by(account_id=hidden["account_id"]).all()
        assert spend == []
        cashflow = CashflowMonthly.query.all()
        # hidden txn amount 12.34 should not appear in outflow if only counted accounts
        hidden_txn_months = {
            row.year_month for row in cashflow if float(row.outflow) >= 999
        }
        assert not hidden_txn_months

    patch = db_client.patch(f"/api/accounts/{hidden['account_id']}", json={"is_hidden": False})
    assert patch.status_code == 200
    assert patch.get_json()["account"]["is_hidden"] is False
    keep = db_client.patch(f"/api/accounts/{dup['account_id']}", json={"keep_duplicate": True})
    assert keep.status_code == 200
    assert keep.get_json()["account"]["keep_duplicate"] is True
    with db_app.app_context():
        overview = build_overview(1)
        assert overview["net_worth"]["cash"] == 1499.0
        assert overview["net_worth"]["liabilities"] == 80.0


def test_pie_handles_zero_and_negatives():
    pie = build_pie(
        [
            {"id": 1, "label": "Checking", "amount": 100},
            {"id": 2, "label": "Empty", "amount": 0},
            {"id": 3, "label": "Overdrawn", "amount": -20},
        ]
    )
    assert pie["total"] == 80.0
    assert pie["has_negatives"] is True
    assert len(pie["slices"]) == 1
    assert pie["slices"][0]["percent"] == 100.0
    assert pie["negatives"][0]["id"] == 3
    empty = build_pie([{"id": 1, "label": "Zero", "amount": 0}])
    assert empty["empty"] is True
    assert empty["slices"] == []


def test_home_section_splits_cash_and_brokerage():
    cash = Account(name="Checking", type="depository", subtype="checking")
    brokerage = Account(name="Brokerage", type="investment", subtype="brokerage")
    k401 = Account(name="401k", type="investment", subtype="401k")
    card = Account(name="Card", type="credit", subtype="credit card")
    assert home_section(cash) == "cash"
    assert home_section(brokerage) == "investments"
    assert home_section(k401) == "retirement"
    assert home_section(card) == "liabilities"


def test_sync_flags_duplicate_from_other_item(db_app, db_client, monkeypatch):
    seed_connected_item(
        db_app,
        plaid_item_id="item-cap",
        account_plaid_id="acct-cap",
        txn_plaid_id="txn-cap",
        institution_name="Capital One",
        account_name="Quicksilver",
        account_mask="5555",
        account_type="credit",
        status="active",
        error=None,
        error_code=None,
        balance="10",
    )
    disc = seed_connected_item(
        db_app,
        plaid_item_id="item-disc",
        account_plaid_id="acct-disc",
        txn_plaid_id="txn-disc",
        institution_name="Discover",
        account_name="Discover it",
        account_mask="0000",
        account_type="credit",
        status="active",
        error=None,
        error_code=None,
        balance="5",
    )

    monkeypatch.setattr(
        "app.services.ingest.plaid_client.get_accounts",
        lambda token: {
            "accounts": [
                {
                    "account_id": "acct-disc",
                    "name": "Discover it",
                    "mask": "0000",
                    "type": "credit",
                    "balances": {"current": 5, "iso_currency_code": "USD"},
                },
                {
                    "account_id": "acct-copied-qs",
                    "name": "Quicksilver",
                    "mask": "5555",
                    "type": "credit",
                    "balances": {"current": 10, "iso_currency_code": "USD"},
                },
            ],
            "item": {},
        },
    )
    monkeypatch.setattr(
        "app.services.ingest.plaid_client.sync_transactions",
        lambda token, cursor=None: {
            "added": [],
            "modified": [],
            "removed": [],
            "next_cursor": "c1",
            "has_more": False,
        },
    )
    monkeypatch.setattr(
        "app.services.ingest.plaid_client.get_investment_holdings",
        lambda token: {"holdings": [], "securities": []},
    )

    res = db_client.post(f"/api/sync/{disc['item_id']}")
    assert res.status_code == 200, res.get_json()
    with db_app.app_context():
        copied = Account.query.filter_by(plaid_account_id="acct-copied-qs").one()
        original = Account.query.filter_by(plaid_account_id="acct-cap").one()
        assert copied.suspected_duplicate_of_id == original.id
        assert is_counted(copied) is False
        overview = build_overview(1)
        assert len(overview["duplicates"]) == 1
