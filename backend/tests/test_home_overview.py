from decimal import Decimal

from app.extensions import db
from app.models import InvestmentHolding, Security
from app.services.home import build_overview, build_pie
from tests.conftest import seed_connected_item


def test_slices_sorted_by_amount_desc():
    pie = build_pie(
        [
            {"id": 1, "label": "Small", "sublabel": "Bank", "amount": 20},
            {"id": 2, "label": "Big", "sublabel": "Bank", "amount": 80},
            {"id": 3, "label": "Mid", "sublabel": "Bank", "amount": 40},
        ]
    )
    assert [row["id"] for row in pie["slices"]] == [2, 3, 1]
    assert pie["slices"][0]["percent"] == 57.14


def test_overview_nests_holdings_under_investment_accounts(db_app):
    brokerage = seed_connected_item(
        db_app,
        plaid_item_id="item-broker",
        account_plaid_id="acct-broker",
        account_name="Brokerage",
        account_type="investment",
        account_mask="2000",
        txn_plaid_id="txn-broker",
        balance="10000.00",
        status="active",
        error=None,
        error_code=None,
        institution_name="Fidelity",
    )
    retirement = seed_connected_item(
        db_app,
        plaid_item_id="item-401k",
        account_plaid_id="acct-401k",
        account_name="Principal 401k",
        account_type="investment",
        account_mask="0001",
        txn_plaid_id="txn-401k",
        balance="50000.00",
        status="active",
        error=None,
        error_code=None,
        institution_name="Principal Financial Group",
    )
    cash = seed_connected_item(
        db_app,
        plaid_item_id="item-cash",
        account_plaid_id="acct-cash",
        account_name="Checking",
        account_type="depository",
        account_mask="1111",
        txn_plaid_id="txn-cash",
        balance="800.00",
        status="active",
        error=None,
        error_code=None,
        institution_name="Truist",
    )

    with db_app.app_context():
        from app.models import Account

        k401 = db.session.get(Account, retirement["account_id"])
        k401.subtype = "401k"
        sec_a = Security(
            plaid_security_id="sec-a", name="Target Date 2050", ticker_symbol="VTTHX"
        )
        sec_b = Security(plaid_security_id="sec-b", name="Bond Fund", ticker_symbol="VBTLX")
        db.session.add_all([sec_a, sec_b])
        db.session.flush()
        db.session.add_all(
            [
                InvestmentHolding(
                    user_id=1,
                    account_id=retirement["account_id"],
                    security_id=sec_a.id,
                    quantity=Decimal("10"),
                    institution_price=Decimal("100"),
                    institution_value=Decimal("1000"),
                ),
                InvestmentHolding(
                    user_id=1,
                    account_id=retirement["account_id"],
                    security_id=sec_b.id,
                    quantity=Decimal("20"),
                    institution_price=Decimal("50"),
                    institution_value=Decimal("4000"),
                ),
            ]
        )
        db.session.commit()

        overview = build_overview(1)
        inv_ids = {row["id"] for row in overview["sections"]["investments"]["slices"]}
        ret_ids = {row["id"] for row in overview["sections"]["retirement"]["slices"]}
        assert brokerage["account_id"] in inv_ids
        assert retirement["account_id"] in ret_ids
        assert cash["account_id"] not in inv_ids
        assert "holdings" not in overview["sections"]["cash"]["slices"][0]

        broker_slice = next(
            row
            for row in overview["sections"]["investments"]["slices"]
            if row["id"] == brokerage["account_id"]
        )
        assert broker_slice["holdings"] == []
        assert broker_slice["sublabel"] == "Fidelity"

        ret_slice = next(
            row
            for row in overview["sections"]["retirement"]["slices"]
            if row["id"] == retirement["account_id"]
        )
        assert [row["ticker"] for row in ret_slice["holdings"]] == ["VBTLX", "VTTHX"]
        assert ret_slice["holdings"][0]["quantity"] == 20.0
        assert ret_slice["holdings"][0]["value"] == 4000.0
        assert ret_slice["holdings"][0]["percent"] == 80.0
        assert ret_slice["holdings"][1]["percent"] == 20.0
        assert ret_slice["holdings"][1]["name"] == "Target Date 2050"


def test_home_overview_endpoint_includes_holdings(db_app, db_client):
    ids = seed_connected_item(
        db_app,
        account_name="Brokerage",
        account_type="investment",
        account_mask="2222",
        balance="2500.00",
        status="active",
        error=None,
        error_code=None,
    )
    res = db_client.get("/api/home/overview")
    assert res.status_code == 200
    body = res.get_json()
    slice_row = next(
        row
        for row in body["sections"]["investments"]["slices"]
        if row["id"] == ids["account_id"]
    )
    assert slice_row["holdings"] == []
    assert "illiquid_assets" in body["net_worth"]
