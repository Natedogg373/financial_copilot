from datetime import date
from decimal import Decimal

from app.extensions import db
from app.models import EquityGrant, IlliquidAsset, IlliquidLot, IlliquidValuation, NetWorthSnapshot
from app.services.home import build_overview
from app.services.illiquid import asset_snapshot, grant_record, portfolio_value
from app.services.mart_refresh import refresh_marts_for_user
from tests.conftest import seed_connected_item


def _add_pe(
    *,
    name="Example Co.",
    shares="1000",
    fmv="4.25",
    as_of=date(2026, 12, 31),
    grant=True,
    today=date(2027, 1, 1),
):
    asset = IlliquidAsset(
        user_id=1, kind="private_equity", name=name, legal_name=f"{name} Inc."
    )
    db.session.add(asset)
    db.session.flush()
    db.session.add(
        IlliquidValuation(
            user_id=1,
            asset_id=asset.id,
            as_of_date=as_of,
            price_per_unit=Decimal(fmv),
        )
    )
    db.session.add(
        IlliquidLot(
            user_id=1,
            asset_id=asset.id,
            quantity=Decimal(shares),
            cost_basis=Decimal("1200"),
            acquired_notes="Early exercise",
        )
    )
    if grant:
        db.session.add(
            EquityGrant(
                user_id=1,
                asset_id=asset.id,
                grant_code="ISO-1",
                grant_type="ISO",
                total_shares=Decimal("5000"),
                vested_shares=Decimal("2500"),
                exercised_shares=Decimal("0"),
                strike_price=Decimal("1.10"),
                expiration_date=today.replace(year=today.year + 1)
                if today.month < 12
                else date(today.year + 1, 1, 15),
            )
        )
    db.session.commit()
    return asset


def test_held_shares_count_at_fmv_grants_are_zero(db_app):
    with db_app.app_context():
        asset = _add_pe()
        snap = asset_snapshot(asset, today=date(2027, 1, 1))
        assert snap["counted_value"] == 4250.0
        assert snap["valuation_method"] == "lots_x_unit_price"
        assert snap["grants"][0]["counted_value"] == 0.0
        assert snap["grants"][0]["counted"] is False
        # Vested unexercised 2500 * max(4.25-1.10, 0) would have been 7875 — must not count.
        assert snap["counted_value"] != 4250.0 + 7875.0
        port = portfolio_value([asset], today=date(2027, 1, 1))
        assert port["total"] == 4250.0


def test_grant_record_never_adds_value():
    grant = EquityGrant(
        grant_code="NSO-9",
        grant_type="NSO",
        total_shares=Decimal("10000"),
        vested_shares=Decimal("10000"),
        exercised_shares=Decimal("0"),
        strike_price=Decimal("0.01"),
        expiration_date=date(2027, 1, 10),
    )
    row = grant_record(grant, today=date(2027, 1, 1))
    assert row["counted_value"] == 0.0
    assert row["counted"] is False
    assert row["expiring_soon"] is True
    assert row["vested_unexercised"] == 10000.0


def test_lots_without_fmv_are_unvalued(db_app):
    with db_app.app_context():
        asset = IlliquidAsset(user_id=1, kind="private_equity", name="No 409A")
        db.session.add(asset)
        db.session.flush()
        db.session.add(IlliquidLot(user_id=1, asset_id=asset.id, quantity=Decimal("500")))
        db.session.commit()
        snap = asset_snapshot(asset)
        assert snap["counted_value"] == 0.0
        assert snap["lots"][0]["status"] == "no_fmv"
        assert snap["valuation_method"] == "lots_x_unit_price"


def test_real_estate_lump_sum_counts(db_app):
    with db_app.app_context():
        asset = IlliquidAsset(user_id=1, kind="real_estate", name="Primary residence")
        db.session.add(asset)
        db.session.flush()
        db.session.add(
            IlliquidValuation(
                user_id=1,
                asset_id=asset.id,
                as_of_date=date(2026, 12, 1),
                total_value=Decimal("450000"),
            )
        )
        db.session.commit()
        snap = asset_snapshot(asset)
        assert snap["counted_value"] == 450000.0
        assert snap["valuation_method"] == "lump_sum"


def test_lots_take_precedence_over_lump_sum(db_app):
    with db_app.app_context():
        asset = IlliquidAsset(user_id=1, kind="private_equity", name="Both marks")
        db.session.add(asset)
        db.session.flush()
        db.session.add(
            IlliquidValuation(
                user_id=1,
                asset_id=asset.id,
                as_of_date=date(2026, 6, 1),
                price_per_unit=Decimal("2"),
                total_value=Decimal("999999"),
            )
        )
        db.session.add(IlliquidLot(user_id=1, asset_id=asset.id, quantity=Decimal("10")))
        db.session.commit()
        snap = asset_snapshot(asset)
        assert snap["counted_value"] == 20.0
        assert snap["valuation_method"] == "lots_x_unit_price"


def test_illiquid_included_in_net_worth_and_overview(db_app):
    seed_connected_item(
        db_app,
        account_name="Checking",
        account_type="depository",
        account_mask="1111",
        balance="1000.00",
        status="active",
        error=None,
        error_code=None,
    )
    with db_app.app_context():
        _add_pe(shares="100", fmv="10")
        stats = refresh_marts_for_user(1)
        assert stats["net_worth"] == 2000.0
        snap = NetWorthSnapshot.query.filter_by(user_id=1).one()
        assert snap.illiquid_assets == Decimal("1000")
        assert snap.liquid_assets == Decimal("1000")
        overview = build_overview(1)
        assert overview["net_worth"]["illiquid_assets"] == 1000.0
        assert overview["net_worth"]["net_worth"] == 2000.0
        assert overview["sections"]["illiquid"]["total"] == 1000.0
        assert overview["sections"]["illiquid"]["slices"][0]["percent"] == 100.0


def test_illiquid_crud_and_grants_do_not_change_total(db_app, db_client):
    res = db_client.post(
        "/api/illiquid/assets",
        json={
            "kind": "private_equity",
            "name": "Example Co.",
            "price_per_unit": 5,
            "as_of_date": "2026-12-31",
            "quantity": 200,
        },
    )
    assert res.status_code == 201, res.get_json()
    body = res.get_json()
    assert body["total"] == 1000.0
    asset_id = body["assets"][0]["id"]

    grant = db_client.post(
        f"/api/illiquid/assets/{asset_id}/grants",
        json={
            "grant_type": "ISO",
            "grant_code": "ISO-1",
            "total_shares": 8000,
            "vested_shares": 4000,
            "exercised_shares": 0,
            "strike_price": 1,
            "expiration_date": "2027-01-20",
        },
    )
    assert grant.status_code == 201
    body = grant.get_json()
    assert body["total"] == 1000.0
    assert body["assets"][0]["grants"][0]["counted_value"] == 0.0
    assert body["warnings"]

    home = db_client.get("/api/illiquid")
    assert home.get_json()["kinds"][0]["id"] == "private_equity"
