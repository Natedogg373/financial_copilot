"""Seeded Flask app for BASE_PATH=/money layout checks. Synthetic data only."""

from __future__ import annotations

import os
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "frontend" / "dist"
LAYOUT_PASSWORD = "verify-pass"


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


def create_layout_app():
    os.environ.setdefault("SECRET_KEY", "layout-verify-secret-not-production")
    os.environ["APP_PASSWORD"] = LAYOUT_PASSWORD
    os.environ["BASE_PATH"] = "/money"
    os.environ["STATIC_FOLDER"] = str(DIST)
    os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
    os.environ["PLAID_CLIENT_ID"] = ""
    os.environ["PLAID_SECRET"] = ""
    os.environ["TOKEN_ENCRYPTION_KEY"] = ""

    from app import create_app
    from app.config import Config
    from app.crypto import encrypt_token
    from app.extensions import db
    from app.models import (
        Account,
        IlliquidAsset,
        IlliquidLot,
        IlliquidValuation,
        InvestmentHolding,
        PlaidItem,
        Security,
        TaxDocument,
        TaxIsoExercise,
        TaxItem,
        TaxYear,
        Transaction,
    )
    from app.services.bootstrap import ensure_default_user

    class LayoutConfig(Config):
        TESTING = False
        BASE_PATH = "/money"
        APP_PASSWORD = LAYOUT_PASSWORD
        STATIC_FOLDER = str(DIST)
        SQLALCHEMY_DATABASE_URI = "sqlite+pysqlite:///:memory:"
        SQLALCHEMY_ENGINE_OPTIONS = {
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
        }

    app = create_app(LayoutConfig)
    with app.app_context():
        db.create_all()
        user = ensure_default_user()
        uid = user.id
        item = PlaidItem(
            user_id=uid,
            plaid_item_id="item-example-broker",
            access_token_encrypted=encrypt_token("access-sandbox-layout"),
            institution_id="ins_example",
            institution_name="Example Brokerage",
            products=["transactions", "investments"],
            status="active",
        )
        db.session.add(item)
        db.session.flush()
        brokerage = Account(
            user_id=uid,
            item_id=item.id,
            plaid_account_id="acct-broker-long",
            name="Taxable brokerage with a very long display name",
            mask="2000",
            type="investment",
            subtype="brokerage",
            currency="USD",
            current_balance=Decimal("128450.00"),
            is_active=True,
        )
        retirement = Account(
            user_id=uid,
            item_id=item.id,
            plaid_account_id="acct-401k",
            name="Example Corp 401(k)",
            mask="0001",
            type="investment",
            subtype="401k",
            currency="USD",
            current_balance=Decimal("88400.00"),
            is_active=True,
        )
        cash = Account(
            user_id=uid,
            item_id=item.id,
            plaid_account_id="acct-checking",
            name="Everyday checking",
            mask="1111",
            type="depository",
            subtype="checking",
            currency="USD",
            current_balance=Decimal("4321.00"),
            is_active=True,
        )
        card = Account(
            user_id=uid,
            item_id=item.id,
            plaid_account_id="acct-card",
            name="Example Rewards Visa",
            mask="4242",
            type="credit",
            subtype="credit card",
            currency="USD",
            current_balance=Decimal("2100.00"),
            is_active=True,
        )
        db.session.add_all([brokerage, retirement, cash, card])
        db.session.flush()
        sec_a = Security(
            plaid_security_id="sec-exlong",
            name="Example Corporation Common Stock Class A",
            ticker_symbol="EXLONG",
        )
        sec_b = Security(
            plaid_security_id="sec-bond",
            name="Example Total Bond Market",
            ticker_symbol="EXBND",
        )
        db.session.add_all([sec_a, sec_b])
        db.session.flush()
        db.session.add_all(
            [
                InvestmentHolding(
                    user_id=uid,
                    account_id=brokerage.id,
                    security_id=sec_a.id,
                    quantity=Decimal("120.5"),
                    institution_price=Decimal("84.20"),
                    institution_value=Decimal("10146.10"),
                ),
                InvestmentHolding(
                    user_id=uid,
                    account_id=retirement.id,
                    security_id=sec_b.id,
                    quantity=Decimal("400"),
                    institution_price=Decimal("22.10"),
                    institution_value=Decimal("8840.00"),
                ),
                Transaction(
                    user_id=uid,
                    account_id=cash.id,
                    plaid_transaction_id="txn-coffee",
                    amount=Decimal("6.40"),
                    date=date(2027, 1, 1),
                    name="Example Coffee Roasters",
                    merchant_name="Example Coffee",
                    pending=False,
                ),
            ]
        )
        pe = IlliquidAsset(
            user_id=uid,
            kind="private_equity",
            name="Example Corp private shares",
        )
        db.session.add(pe)
        db.session.flush()
        db.session.add_all(
            [
                IlliquidLot(
                    user_id=uid,
                    asset_id=pe.id,
                    quantity=Decimal("500"),
                    cost_basis=Decimal("2500"),
                ),
                IlliquidValuation(
                    user_id=uid,
                    asset_id=pe.id,
                    as_of_date=date(2026, 9, 1),
                    price_per_unit=Decimal("12.50"),
                ),
            ]
        )
        db.session.add_all(
            [
                TaxYear(
                    user_id=uid,
                    year=2026,
                    status="preparing",
                    filing_method="FreeTaxUSA",
                    states=["CA"],
                    refund_or_owed=Decimal("-420.00"),
                    refund_or_owed_confirmed=False,
                ),
                TaxYear(
                    user_id=uid,
                    year=2024,
                    status="unknown",
                    filing_method="FreeTaxUSA",
                    states=["CA"],
                    refund_or_owed=Decimal("880.00"),
                    refund_or_owed_confirmed=True,
                ),
                TaxDocument(
                    user_id=uid,
                    year=2026,
                    form_type="W-2",
                    kind="form",
                    issuer="Example Corp",
                    status="received",
                    received_date=date(2027, 1, 20),
                ),
                TaxDocument(
                    user_id=uid,
                    year=2026,
                    form_type="1099-B",
                    kind="form",
                    issuer="Example Brokerage",
                    status="expected",
                    expected_by=date(2027, 2, 15),
                ),
                TaxItem(
                    user_id=uid,
                    year=2026,
                    kind="issue",
                    title="Confirm HSA family coverage",
                    detail="Synthetic fixture: did Example Health show family coverage?",
                    severity="watch",
                    status="open",
                ),
                TaxIsoExercise(
                    user_id=uid,
                    year=2026,
                    exercised_on=date(2026, 6, 15),
                    grant="EX-ISO-1",
                    shares=Decimal("100"),
                    strike=Decimal("1.10"),
                    fmv=Decimal("4.25"),
                ),
                TaxIsoExercise(
                    user_id=uid,
                    year=2026,
                    exercised_on=date(2026, 11, 2),
                    grant="EX-ISO-2",
                    shares=Decimal("250"),
                    strike=Decimal("2.00"),
                    fmv=Decimal("9.40"),
                ),
            ]
        )
        db.session.commit()
    return app
