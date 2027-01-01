from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from app.extensions import db
from app.models import Account, SpendingByCategoryMonthly, Transaction
from app.models.categorize import MerchantCategoryRule, TransactionCategoryOverride
from app.services.budget import build_monthly_budget, recategorize_transaction
from app.services.classify import (
    DEFAULT_MERCHANT_RULES,
    classify_spend,
    ensure_default_merchant_rules,
    load_classify_context,
)
from app.services.forecast.series import build_monthly_flows
from app.services.mart_refresh import refresh_marts_for_user
from tests.conftest import seed_connected_item


def _acct(**kwargs):
    defaults = dict(
        id=1,
        type="credit",
        subtype="credit card",
        is_active=True,
        is_hidden=False,
        keep_duplicate=False,
        suspected_duplicate_of_id=None,
    )
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def _txn(**kwargs):
    defaults = dict(
        id=1,
        pending=False,
        amount=Decimal("12.00"),
        name="Store",
        merchant_name="Store",
        personal_finance_category={"primary": "OTHER", "detailed": "OTHER_OTHER"},
        category=None,
    )
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def _rule(**kwargs):
    defaults = dict(
        id=1,
        pattern="store",
        match_type="contains",
        category_key="spend:groceries",
        priority=100,
        enabled=True,
    )
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def test_nespresso_coffee_groceries_other_all_map_to_groceries():
    rules = [_rule(pattern="nespresso", match_type="contains", category_key="spend:groceries")]
    acct = _acct()
    for pfc in (
        {"primary": "FOOD_AND_DRINK", "detailed": "FOOD_AND_DRINK_COFFEE"},
        {"primary": "FOOD_AND_DRINK", "detailed": "FOOD_AND_DRINK_GROCERIES"},
        {"primary": "OTHER", "detailed": "OTHER_OTHER"},
    ):
        out = classify_spend(
            _txn(merchant_name="Nespresso", name="NESPRESSO STORE", personal_finance_category=pfc),
            acct,
            rules=rules,
        )
        assert out.included is True
        assert out.category_key == "spend:groceries", pfc


def test_costco_gas_is_transportation_not_groceries():
    rules = [
        _rule(id=1, pattern="costco", match_type="contains", category_key="spend:groceries", priority=80),
        _rule(
            id=2,
            pattern="costco gas",
            match_type="contains",
            category_key="spend:transportation",
            priority=200,
        ),
    ]
    out = classify_spend(
        _txn(
            merchant_name="Costco Gas",
            name="COSTCO GAS #123",
            personal_finance_category={
                "primary": "TRANSPORTATION",
                "detailed": "TRANSPORTATION_GAS",
            },
        ),
        _acct(),
        rules=rules,
    )
    assert out.category_key == "spend:transportation"
    # Store-name hints must not override TRANSPORTATION_GAS (the original Costco bug).
    # User merchant rules still win; this is the heuristic-only path.
    out2 = classify_spend(
        _txn(
            merchant_name="Costco Gas",
            name="COSTCO GAS #123",
            personal_finance_category={
                "primary": "TRANSPORTATION",
                "detailed": "TRANSPORTATION_GAS",
            },
        ),
        _acct(),
        rules=[],
    )
    assert out2.category_key == "spend:transportation"
    assert out2.reason == "heuristic_gas_parking_toll"


def test_conflicting_rules_are_deterministic():
    rules = [
        _rule(id=9, pattern="acme market", match_type="contains", category_key="spend:dining", priority=50),
        _rule(id=3, pattern="acme market", match_type="exact", category_key="spend:groceries", priority=1),
        _rule(id=4, pattern="acme", match_type="contains", category_key="spend:general", priority=999),
    ]
    out = classify_spend(
        _txn(merchant_name="Acme Market", name="ACME MARKET"),
        _acct(),
        rules=rules,
    )
    assert out.category_key == "spend:groceries"
    assert out.reason == "merchant_rule"


def test_transfers_and_card_payments_excluded_unless_rule():
    acct = _acct(type="depository", subtype="checking")
    transfer = classify_spend(
        _txn(
            name="Transfer to Savings",
            merchant_name=None,
            personal_finance_category={
                "primary": "TRANSFER_OUT",
                "detailed": "TRANSFER_OUT_ACCOUNT_TRANSFER",
            },
        ),
        acct,
    )
    assert transfer.included is False
    assert transfer.reason == "transfer"

    card_pay = classify_spend(
        _txn(
            name="Payment Thank You",
            personal_finance_category={
                "primary": "LOAN_PAYMENTS",
                "detailed": "LOAN_PAYMENTS_CREDIT_CARD_PAYMENT",
            },
        ),
        acct,
    )
    assert card_pay.included is False
    assert card_pay.reason == "card_payment"

    forced = classify_spend(
        _txn(
            name="Transfer to Savings",
            merchant_name="Forced Spend Co",
            personal_finance_category={
                "primary": "TRANSFER_OUT",
                "detailed": "TRANSFER_OUT_ACCOUNT_TRANSFER",
            },
        ),
        acct,
        rules=[
            _rule(
                pattern="forced spend co",
                match_type="contains",
                category_key="spend:general",
            )
        ],
    )
    assert forced.included is True
    assert forced.category_key == "spend:general"


def test_pending_hidden_and_unsupported_excluded():
    assert classify_spend(_txn(pending=True), _acct()).reason == "pending"
    hidden = _acct(is_hidden=True)
    assert classify_spend(_txn(), hidden).reason == "hidden_or_duplicate"
    dup = _acct(suspected_duplicate_of_id=9, keep_duplicate=False)
    assert classify_spend(_txn(), dup).reason == "hidden_or_duplicate"
    inv = _acct(type="investment", subtype="brokerage")
    assert classify_spend(_txn(), inv).reason == "unsupported_account"


def test_costco_hint_does_not_override_unrelated_transport_without_gas():
    # Parking at a Costco lot: TRANSPORTATION_PARKING still transportation.
    out = classify_spend(
        _txn(
            merchant_name="Costco",
            name="COSTCO WHSE",
            personal_finance_category={
                "primary": "TRANSPORTATION",
                "detailed": "TRANSPORTATION_PARKING",
            },
        ),
        _acct(),
    )
    assert out.category_key == "spend:transportation"


def _seed_spend_txn(
    app,
    *,
    plaid_txn_id,
    name,
    merchant_name,
    amount,
    pfc,
    account_plaid_id="acct-card",
    account_name="Test Card",
    account_type="credit",
    mask="0001",
    is_hidden=False,
    item_suffix="a",
    txn_date=None,
):
    ids = seed_connected_item(
        app,
        plaid_item_id=f"item-{item_suffix}-{plaid_txn_id}",
        account_plaid_id=account_plaid_id,
        txn_plaid_id=plaid_txn_id,
        institution_name="Test Bank",
        account_name=account_name,
        account_mask=mask,
        account_type=account_type,
        balance="10.00",
        status="active",
        error=None,
        error_code=None,
    )
    with app.app_context():
        txn = Transaction.query.filter_by(plaid_transaction_id=plaid_txn_id).one()
        txn.name = name
        txn.merchant_name = merchant_name
        txn.amount = Decimal(str(amount))
        txn.pending = False
        txn.personal_finance_category = pfc
        txn.date = txn_date or date.today().replace(day=2)
        acct = db.session.get(Account, ids["account_id"])
        acct.is_hidden = is_hidden
        db.session.commit()
        return {"transaction_id": txn.id, "account_id": ids["account_id"], "item_id": ids["item_id"]}


def test_budget_totals_equal_sum_of_included_txns(db_app):
    today = date.today()
    _seed_spend_txn(
        db_app,
        plaid_txn_id="txn-nes-coffee",
        name="NESPRESSO STORE",
        merchant_name="Nespresso",
        amount="10.00",
        pfc={"primary": "FOOD_AND_DRINK", "detailed": "FOOD_AND_DRINK_COFFEE"},
        item_suffix="n1",
        account_plaid_id="acct-n1",
    )
    _seed_spend_txn(
        db_app,
        plaid_txn_id="txn-nes-other",
        name="Nespresso",
        merchant_name="Nespresso",
        amount="7.50",
        pfc={"primary": "OTHER", "detailed": "OTHER_OTHER"},
        item_suffix="n2",
        account_plaid_id="acct-n2",
    )
    _seed_spend_txn(
        db_app,
        plaid_txn_id="txn-transfer",
        name="Transfer to Savings",
        merchant_name=None,
        amount="200.00",
        pfc={"primary": "TRANSFER_OUT", "detailed": "TRANSFER_OUT_ACCOUNT_TRANSFER"},
        account_type="depository",
        item_suffix="t1",
        account_plaid_id="acct-t1",
    )
    with db_app.app_context():
        ensure_default_merchant_rules(1)
        budget = build_monthly_budget(1, today.strftime("%Y-%m"))
        groc = next(c for c in budget["categories"] if c["category_key"] == "spend:groceries")
        assert groc["spent"] == 17.5
        included = []
        for cat in budget["categories"]:
            included.extend(cat["transactions"])
        assert abs(sum(t["amount"] for t in included) - budget["total_spent"]) < 0.001
        keys = [t["id"] for t in included]
        assert len(keys) == len(set(keys))
        assert not any(c["category_key"] == "spend:dining" and c["spent"] == 10 for c in budget["categories"])


def test_hidden_duplicate_excluded_from_budget_forecast_and_marts(db_app):
    today = date.today()
    visible = _seed_spend_txn(
        db_app,
        plaid_txn_id="txn-vis",
        name="Coffee Shop",
        merchant_name="Coffee Shop",
        amount="5.00",
        pfc={"primary": "FOOD_AND_DRINK", "detailed": "FOOD_AND_DRINK_COFFEE"},
        item_suffix="v",
        account_plaid_id="acct-vis",
        mask="1111",
    )
    hidden = _seed_spend_txn(
        db_app,
        plaid_txn_id="txn-hid",
        name="Coffee Shop",
        merchant_name="Coffee Shop",
        amount="5.00",
        pfc={"primary": "FOOD_AND_DRINK", "detailed": "FOOD_AND_DRINK_COFFEE"},
        item_suffix="h",
        account_plaid_id="acct-hid",
        mask="1111",
        is_hidden=True,
    )
    with db_app.app_context():
        acct = db.session.get(Account, hidden["account_id"])
        acct.suspected_duplicate_of_id = visible["account_id"]
        db.session.commit()
        budget = build_monthly_budget(1, today.strftime("%Y-%m"))
        dining = next(c for c in budget["categories"] if c["category_key"] == "spend:dining")
        assert dining["spent"] == 5.0
        ids = {t["id"] for t in dining["transactions"]}
        assert visible["transaction_id"] in ids
        assert hidden["transaction_id"] not in ids

        flows = build_monthly_flows(1, history_months=3)
        ym = today.strftime("%Y-%m")
        dining_hist = float(flows["by_category"].get("spend:dining", {}).get(ym, 0) or 0)
        assert dining_hist == 5.0

        refresh_marts_for_user(1)
        mart_rows = SpendingByCategoryMonthly.query.filter_by(account_id=hidden["account_id"]).all()
        assert mart_rows == []


def test_override_survives_sync(db_app, db_client, monkeypatch):
    ids = _seed_spend_txn(
        db_app,
        plaid_txn_id="txn-ov",
        name="Cafe Example",
        merchant_name="Cafe Example",
        amount="8.00",
        pfc={"primary": "FOOD_AND_DRINK", "detailed": "FOOD_AND_DRINK_COFFEE"},
        item_suffix="ov",
        account_plaid_id="acct-ov",
    )
    with db_app.app_context():
        recategorize_transaction(1, ids["transaction_id"], "spend:groceries", apply_to="transaction")
        override = TransactionCategoryOverride.query.filter_by(
            transaction_id=ids["transaction_id"]
        ).one()
        assert override.category_key == "spend:groceries"

    monkeypatch.setattr(
        "app.services.ingest.plaid_client.get_accounts",
        lambda token: {
            "accounts": [
                {
                    "account_id": "acct-ov",
                    "name": "Test Card",
                    "mask": "0001",
                    "type": "credit",
                    "balances": {"current": 10, "iso_currency_code": "USD"},
                }
            ],
            "item": {},
        },
    )
    monkeypatch.setattr(
        "app.services.ingest.plaid_client.sync_transactions",
        lambda token, cursor=None: {
            "added": [],
            "modified": [
                {
                    "transaction_id": "txn-ov",
                    "account_id": "acct-ov",
                    "amount": 8.00,
                    "date": date.today().isoformat(),
                    "name": "Cafe Example",
                    "merchant_name": "Cafe Example",
                    "pending": False,
                    "personal_finance_category": {
                        "primary": "FOOD_AND_DRINK",
                        "detailed": "FOOD_AND_DRINK_COFFEE",
                    },
                }
            ],
            "removed": [],
            "next_cursor": "c-ov",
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
        txn = Transaction.query.filter_by(plaid_transaction_id="txn-ov").one()
        override = TransactionCategoryOverride.query.filter_by(transaction_id=txn.id).one()
        assert override.category_key == "spend:groceries"
        ctx = load_classify_context(1)
        acct = db.session.get(Account, txn.account_id)
        out = ctx.classify(txn, acct)
        assert out.category_key == "spend:groceries"
        assert out.reason == "transaction_override"


def test_recategorize_merchant_rule_via_api(db_app, db_client):
    today = date.today()
    first = _seed_spend_txn(
        db_app,
        plaid_txn_id="txn-m1",
        name="Example Mart",
        merchant_name="Example Mart",
        amount="3.00",
        pfc={"primary": "GENERAL_MERCHANDISE", "detailed": "GENERAL_MERCHANDISE_OTHER"},
        item_suffix="m1",
        account_plaid_id="acct-m1",
    )
    _seed_spend_txn(
        db_app,
        plaid_txn_id="txn-m2",
        name="Example Mart",
        merchant_name="Example Mart",
        amount="4.00",
        pfc={"primary": "GENERAL_MERCHANDISE", "detailed": "GENERAL_MERCHANDISE_OTHER"},
        item_suffix="m2",
        account_plaid_id="acct-m2",
    )
    res = db_client.post(
        "/api/budget/recategorize",
        json={
            "transaction_id": first["transaction_id"],
            "category_key": "spend:groceries",
            "apply_to": "merchant",
        },
    )
    assert res.status_code == 200, res.get_json()
    with db_app.app_context():
        budget = build_monthly_budget(1, today.strftime("%Y-%m"))
        groc = next(c for c in budget["categories"] if c["category_key"] == "spend:groceries")
        assert groc["spent"] == 7.0
        rule = MerchantCategoryRule.query.filter_by(
            user_id=1, pattern="example mart", match_type="exact"
        ).one()
        assert rule.category_key == "spend:groceries"


def test_default_merchant_patterns():
    rules = [
        SimpleNamespace(id=i, enabled=True, **spec)
        for i, spec in enumerate(DEFAULT_MERCHANT_RULES, 1)
    ]
    cases = [
        ("Nespresso", "NESPRESSO STORE", "spend:groceries"),
        ("Costco Gas", "COSTCO GAS #9", "spend:transportation"),
        ("Tesla", "TESLA SUPERCHARGER", "spend:transportation"),
        (None, "COT*FLT 4481", "spend:travel"),
        (None, "COT*CAR AUSTIN", "spend:travel"),
        ("Uchi", "UCHI AUSTIN", "spend:dining"),
        ("The Mayors House", "THE MAYORS HOUSE", "spend:dining"),
        ("LDU", "LDU", "spend:dining"),
        ("Total Wine", "TOTAL WINE AND MORE", "spend:general"),
        ("Uptown Liquors", "UPTOWN LIQUORS", "spend:general"),
        ("Rhythm Energy", "RHYTHM ENERGY", "spend:housing"),
        (None, "CEDAR CREST GOLF", "spend:entertainment"),
        ("HBO Max", "HBO MAX", "spend:entertainment"),
        ("Xbox", "XBOX LIVE", "spend:entertainment"),
    ]
    for merchant, name, key in cases:
        out = classify_spend(
            _txn(merchant_name=merchant, name=name),
            _acct(),
            rules=rules,
        )
        assert out.included is True
        assert out.category_key == key, (merchant, name, out.category_key)


def test_liquor_stores_are_general_not_dining():
    """PFC beer/wine/liquor and name hints would otherwise land these in Dining."""
    rules = [
        SimpleNamespace(id=i, enabled=True, **spec)
        for i, spec in enumerate(DEFAULT_MERCHANT_RULES, 1)
    ]
    pfc = {
        "primary": "FOOD_AND_DRINK",
        "detailed": "FOOD_AND_DRINK_BEER_WINE_AND_LIQUOR",
    }
    for merchant, name in (
        ("Total Wine", "TOTAL WINE AND MORE"),
        ("Uptown Liquors", "UPTOWN LIQUORS"),
    ):
        without = classify_spend(_txn(merchant_name=merchant, name=name, personal_finance_category=pfc), _acct())
        assert without.category_key == "spend:dining", (merchant, without.category_key)
        with_rules = classify_spend(
            _txn(merchant_name=merchant, name=name, personal_finance_category=pfc),
            _acct(),
            rules=rules,
        )
        assert with_rules.category_key == "spend:general", (merchant, with_rules.category_key)


def test_inactive_account_history_still_in_budget(db_app):
    today = date.today()
    ids = _seed_spend_txn(
        db_app,
        plaid_txn_id="txn-old",
        name="Corner Market",
        merchant_name="Corner Market",
        amount="6.00",
        pfc={"primary": "FOOD_AND_DRINK", "detailed": "FOOD_AND_DRINK_GROCERIES"},
        item_suffix="old",
        account_plaid_id="acct-old",
    )
    with db_app.app_context():
        acct = db.session.get(Account, ids["account_id"])
        acct.is_active = False
        db.session.commit()
        budget = build_monthly_budget(1, today.strftime("%Y-%m"))
        groc = next(c for c in budget["categories"] if c["category_key"] == "spend:groceries")
        assert groc["spent"] == 6.0


def test_forecast_card_payment_in_spend_total_not_categories(db_app):
    today = date.today()
    _seed_spend_txn(
        db_app,
        plaid_txn_id="txn-pay",
        name="Payment Thank You",
        merchant_name=None,
        amount="80.00",
        pfc={
            "primary": "LOAN_PAYMENTS",
            "detailed": "LOAN_PAYMENTS_CREDIT_CARD_PAYMENT",
        },
        account_type="depository",
        item_suffix="pay",
        account_plaid_id="acct-pay",
        account_name="Checking",
    )
    _seed_spend_txn(
        db_app,
        plaid_txn_id="txn-groc",
        name="Corner Market",
        merchant_name="Corner Market",
        amount="11.00",
        pfc={"primary": "FOOD_AND_DRINK", "detailed": "FOOD_AND_DRINK_GROCERIES"},
        item_suffix="groc",
        account_plaid_id="acct-groc",
    )
    with db_app.app_context():
        flows = build_monthly_flows(1, history_months=3)
        ym = today.strftime("%Y-%m")
        # Card payment is depository outflow for the holistic total only.
        assert float(flows["spend_monthly"].get(ym, 0)) == 80.0
        groc = float(flows["by_category"].get("spend:groceries", {}).get(ym, 0) or 0)
        assert groc == 11.0
        assert "spend:general" not in flows["by_category"] or float(
            flows["by_category"].get("spend:general", {}).get(ym, 0) or 0
        ) == 0


def test_override_carries_pending_to_posted(db_app, db_client, monkeypatch):
    ids = _seed_spend_txn(
        db_app,
        plaid_txn_id="txn-pending",
        name="Cafe Example",
        merchant_name="Cafe Example",
        amount="9.00",
        pfc={"primary": "FOOD_AND_DRINK", "detailed": "FOOD_AND_DRINK_COFFEE"},
        item_suffix="pend",
        account_plaid_id="acct-pend",
    )
    with db_app.app_context():
        txn = db.session.get(Transaction, ids["transaction_id"])
        txn.pending = True
        db.session.commit()
        recategorize_transaction(1, ids["transaction_id"], "spend:groceries", apply_to="transaction")

    monkeypatch.setattr(
        "app.services.ingest.plaid_client.get_accounts",
        lambda token: {
            "accounts": [
                {
                    "account_id": "acct-pend",
                    "name": "Test Card",
                    "mask": "0001",
                    "type": "credit",
                    "balances": {"current": 10, "iso_currency_code": "USD"},
                }
            ],
            "item": {},
        },
    )
    monkeypatch.setattr(
        "app.services.ingest.plaid_client.sync_transactions",
        lambda token, cursor=None: {
            "added": [
                {
                    "transaction_id": "txn-posted",
                    "pending_transaction_id": "txn-pending",
                    "account_id": "acct-pend",
                    "amount": 9.00,
                    "date": date.today().isoformat(),
                    "name": "Cafe Example",
                    "merchant_name": "Cafe Example",
                    "pending": False,
                    "personal_finance_category": {
                        "primary": "FOOD_AND_DRINK",
                        "detailed": "FOOD_AND_DRINK_COFFEE",
                    },
                }
            ],
            "modified": [],
            "removed": [{"transaction_id": "txn-pending"}],
            "next_cursor": "c-pend",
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
        posted = Transaction.query.filter_by(plaid_transaction_id="txn-posted").one()
        assert Transaction.query.filter_by(plaid_transaction_id="txn-pending").first() is None
        override = TransactionCategoryOverride.query.filter_by(transaction_id=posted.id).one()
        assert override.category_key == "spend:groceries"
        ctx = load_classify_context(1)
        out = ctx.classify(posted, db.session.get(Account, posted.account_id))
        assert out.reason == "transaction_override"
        assert out.category_key == "spend:groceries"
