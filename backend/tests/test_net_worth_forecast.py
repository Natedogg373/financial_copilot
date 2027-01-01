from datetime import date
from decimal import Decimal

from app.extensions import db
from app.models import IlliquidAsset, IlliquidLot, IlliquidValuation
from app.services.forecast.compose import (
    DEFAULT_BROKERAGE_GROWTH_ANNUAL,
    DEFAULT_ILLIQUID_GROWTH_ANNUAL,
    NW_ILLIQUID_KEY,
    compose_forecast,
    get_net_worth_plan,
    home_net_worth_components,
    upsert_assumption,
)
from app.services.home import build_overview
from tests.conftest import seed_connected_item


def _seed_home_buckets(db_app):
    seed_connected_item(
        db_app,
        plaid_item_id="item-cash",
        account_plaid_id="acct-cash",
        txn_plaid_id="txn-cash",
        account_name="Checking",
        account_type="depository",
        account_mask="1111",
        balance="10000.00",
        status="active",
        error=None,
        error_code=None,
    )
    seed_connected_item(
        db_app,
        plaid_item_id="item-brokerage",
        account_plaid_id="acct-brokerage",
        txn_plaid_id="txn-brokerage",
        account_name="Brokerage",
        account_type="investment",
        account_mask="2222",
        balance="20000.00",
        status="active",
        error=None,
        error_code=None,
    )
    seed_connected_item(
        db_app,
        plaid_item_id="item-401k",
        account_plaid_id="acct-401k",
        txn_plaid_id="txn-401k",
        account_name="401k",
        account_type="investment",
        account_mask="3333",
        balance="30000.00",
        status="active",
        error=None,
        error_code=None,
    )
    seed_connected_item(
        db_app,
        plaid_item_id="item-card",
        account_plaid_id="acct-card",
        txn_plaid_id="txn-card",
        account_name="Credit card",
        account_type="credit",
        account_mask="4444",
        balance="2000.00",
        status="active",
        error=None,
        error_code=None,
    )
    with db_app.app_context():
        from app.models import Account

        acct = Account.query.filter_by(plaid_account_id="acct-401k").one()
        acct.subtype = "401k"
        db.session.commit()

        asset = IlliquidAsset(user_id=1, kind="private_equity", name="Example Co.")
        db.session.add(asset)
        db.session.flush()
        db.session.add(
            IlliquidValuation(
                user_id=1,
                asset_id=asset.id,
                as_of_date=date(2026, 12, 31),
                price_per_unit=Decimal("5"),
            )
        )
        db.session.add(
            IlliquidLot(
                user_id=1,
                asset_id=asset.id,
                quantity=Decimal("1000"),
            )
        )
        db.session.commit()


def test_net_worth_start_matches_home(db_app):
    _seed_home_buckets(db_app)
    with db_app.app_context():
        home = build_overview(1)["net_worth"]
        components = home_net_worth_components(1)
        chart = compose_forecast(1, mode="net_worth", horizon_years=1)
        assert components["net_worth"] == home["net_worth"]
        assert chart["starting_net_worth"] == home["net_worth"]
        assert chart["starting_net_worth"] == 63000.0
        start = chart["points"][0]
        assert start["is_start"] is True
        assert start["actual"] == home["net_worth"]
        assert start["forecast"] == home["net_worth"]
        assert start["cash"] == 10000.0
        assert start["brokerage"] == 20000.0
        assert start["retirement"] == 30000.0
        assert start["illiquid"] == 5000.0
        assert start["liabilities"] == 2000.0


def test_illiquid_held_flat_unless_growth_override(db_app):
    _seed_home_buckets(db_app)
    with db_app.app_context():
        plan = get_net_worth_plan(1)
        assert plan["illiquid_growth_annual"] == DEFAULT_ILLIQUID_GROWTH_ANNUAL
        assert plan["illiquid_held_at_mark"] is True
        assert plan["brokerage_growth_annual"] == DEFAULT_BROKERAGE_GROWTH_ANNUAL

        chart = compose_forecast(1, mode="net_worth", horizon_years=1)
        illiquids = [p["illiquid"] for p in chart["points"]]
        assert illiquids
        assert all(abs(v - 5000.0) < 1e-6 for v in illiquids)
        liabilities = [p["liabilities"] for p in chart["points"]]
        assert all(abs(v - 2000.0) < 1e-6 for v in liabilities)

        upsert_assumption(
            1,
            {
                "category_key": NW_ILLIQUID_KEY,
                "label": "Illiquid growth",
                "flow_type": "growth",
                "trend_annual_override": 0.12,
            },
        )
        grown = compose_forecast(1, mode="net_worth", horizon_years=1)
        assert grown["net_worth_plan"]["illiquid_held_at_mark"] is False
        assert grown["net_worth_plan"]["illiquid_growth_annual"] == 0.12
        later = grown["points"][-1]["illiquid"]
        assert later > 5000.0
        # 12% annual compounded monthly over 12 months ≈ 12%.
        assert abs(later / 5000.0 - 1.12) < 0.002


def test_components_sum_to_net_worth(db_app):
    _seed_home_buckets(db_app)
    with db_app.app_context():
        chart = compose_forecast(1, mode="net_worth", horizon_years=2)
        assert chart["mode"] == "net_worth"
        assert len(chart["points"]) == 1 + 24
        for point in chart["points"]:
            expected = (
                point["cash"]
                + point["brokerage"]
                + point["retirement"]
                + point["illiquid"]
                - point["liabilities"]
            )
            assert abs(point["net_worth"] - expected) < 1e-6
            assert abs(point["forecast"] - expected) < 1e-6


def test_nw_assumption_keys_are_not_spend(db_app):
    _seed_home_buckets(db_app)
    with db_app.app_context():
        before = compose_forecast(1, mode="spend", horizon_years=1)
        upsert_assumption(
            1,
            {
                "category_key": NW_ILLIQUID_KEY,
                "label": "Illiquid growth",
                "flow_type": "spend",
                "trailing_avg_override": 9999,
                "trend_annual_override": 0.0,
            },
        )
        after = compose_forecast(1, mode="spend", horizon_years=1)
        assert [p["forecast"] for p in before["points"]] == [p["forecast"] for p in after["points"]]


def test_forecast_chart_accepts_net_worth_mode(db_app, db_client):
    _seed_home_buckets(db_app)
    res = db_client.get("/api/forecast/chart?mode=net_worth&horizon_years=1")
    assert res.status_code == 200, res.get_json()
    body = res.get_json()
    assert body["mode"] == "net_worth"
    assert body["starting_net_worth"] == 63000.0
    assert body["net_worth_plan"]["illiquid_held_at_mark"] is True
    assert body["points"][0]["is_start"] is True
    bad = db_client.get("/api/forecast/chart?mode=nope")
    assert bad.status_code == 400
