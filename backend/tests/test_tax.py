import hashlib
import importlib.util
from datetime import date
from io import BytesIO
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import StaticPool

from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext

from app.extensions import db
from app.models.tax import TaxDocument
from app.services.tax import bargain_element, document_readiness, federal_deadline


SYNTHETIC_PDF = b"%PDF-1.4\n%synthetic-fixture\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _load_revision():
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "009_tax_schema.py"
    spec = importlib.util.spec_from_file_location("rev_009_tax_schema", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_federal_deadline_skips_weekend():
    assert federal_deadline(2026) == date(2027, 4, 15)
    assert federal_deadline(2022) == date(2023, 4, 17)


def test_bargain_element():
    assert bargain_element(100, 1.10, 4.25) == pytest.approx(315.0)


def test_tax_migration_upgrade_downgrade(tmp_path):
    rev = _load_revision()
    engine = create_engine(f"sqlite:///{tmp_path}/taxmig.db")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            rev.upgrade()
            tables = inspect(conn).get_table_names()
            for name in ("tax_years", "tax_documents", "tax_items", "tax_iso_exercises"):
                assert name in tables
            rev.downgrade()
            tables_after = inspect(conn).get_table_names()
            for name in ("tax_years", "tax_documents", "tax_items", "tax_iso_exercises"):
                assert name not in tables_after
            assert "users" in tables_after


def _seed_year(client, year=2026, **fields):
    body = {"status": "preparing", "filing_method": "FreeTaxUSA", "states": ["CA"], **fields}
    res = client.put(f"/api/tax/years/{year}", json=body)
    assert res.status_code == 200, res.get_json()
    return res.get_json()["year"]


def test_create_year_document_item_exercise_and_readiness(db_client):
    _seed_year(db_client, 2026)
    waiting = db_client.post(
        "/api/tax/years/2026/documents",
        json={
            "form_type": "W-2",
            "issuer": "Example Corp",
            "status": "expected",
            "expected_by": "2027-01-31",
            "key_amounts": {"wages": 80000, "federal_withholding": 12000},
        },
    )
    assert waiting.status_code == 201, waiting.get_json()
    in_hand = db_client.post(
        "/api/tax/years/2026/documents",
        json={
            "form_type": "1099-INT",
            "issuer": "Example Bank",
            "status": "received",
            "received_date": "2027-01-12",
        },
    )
    assert in_hand.status_code == 201
    portal = db_client.post(
        "/api/tax/years/2026/documents",
        json={
            "form_type": "1099-B",
            "issuer": "Example Brokerage",
            "status": "available_in_portal",
        },
    )
    assert portal.status_code == 201
    skip = db_client.post(
        "/api/tax/years/2026/documents",
        json={"form_type": "1098", "issuer": "Example Lender", "status": "not_needed"},
    )
    assert skip.status_code == 201

    item = db_client.post(
        "/api/tax/years/2026/items",
        json={
            "kind": "issue",
            "title": "401(k) vs annual limit",
            "detail": "Employee deferrals vs the **synthetic** IRS limit.",
            "severity": "watch",
            "amount": 23000,
        },
    )
    assert item.status_code == 201
    question = db_client.post(
        "/api/tax/years/2026/items",
        json={
            "kind": "question",
            "title": "Confirm HSA contribution",
            "detail": "Did Example Health show family coverage all year?",
            "severity": "info",
        },
    )
    assert question.status_code == 201
    ex = db_client.post(
        "/api/tax/years/2026/exercises",
        json={
            "exercised_on": "2026-06-15",
            "grant": "EX-1",
            "shares": 100,
            "strike": 1.1,
            "fmv": 4.25,
        },
    )
    assert ex.status_code == 201, ex.get_json()
    assert ex.get_json()["exercise"]["bargain_element"] == pytest.approx(315.0)

    year = db_client.get("/api/tax/years/2026")
    assert year.status_code == 200
    body = year.get_json()
    assert body["readiness"]["in_hand"] == 1
    assert body["readiness"]["expected"] == 3
    assert body["readiness"]["missing"] == 2
    assert body["bargain_element_total"] == pytest.approx(315.0)
    assert body["questions"][0]["title"].startswith("Confirm HSA")
    assert body["deadline"] == "2027-04-15"

    overview = db_client.get("/api/tax/overview").get_json()
    assert overview["prep_year"] == 2026
    assert overview["years"][0]["missing_docs"] is True


def test_create_received_does_not_invent_date_mark_in_stamps_today(db_client):
    _seed_year(db_client, 2026)
    created = db_client.post(
        "/api/tax/years/2026/documents",
        json={"form_type": "W-2", "issuer": "Example Corp", "status": "received"},
    )
    assert created.status_code == 201
    body = created.get_json()["document"]
    assert body["status"] == "received"
    assert body["received_date"] is None

    waiting = db_client.post(
        "/api/tax/years/2026/documents",
        json={"form_type": "1099-INT", "issuer": "Example Bank", "status": "expected"},
    )
    doc_id = waiting.get_json()["document"]["id"]
    marked = db_client.patch(f"/api/tax/documents/{doc_id}", json={"status": "received"})
    assert marked.status_code == 200
    assert marked.get_json()["document"]["received_date"] == date.today().isoformat()


def test_upload_download_roundtrip_sha256(db_client):
    _seed_year(db_client, 2026)
    created = db_client.post(
        "/api/tax/years/2026/documents",
        json={"form_type": "3921", "issuer": "Example Corp", "status": "expected"},
    )
    doc_id = created.get_json()["document"]["id"]
    digest = hashlib.sha256(SYNTHETIC_PDF).hexdigest()

    upload = db_client.put(
        f"/api/tax/documents/{doc_id}/file",
        data={"file": (BytesIO(SYNTHETIC_PDF), "example-3921.pdf")},
        content_type="multipart/form-data",
    )
    assert upload.status_code == 200, upload.get_json()
    meta = upload.get_json()["document"]
    assert meta["sha256"] == digest
    assert meta["size"] == len(SYNTHETIC_PDF)
    assert meta["filename"] == "example-3921.pdf"
    assert meta["status"] == "received"
    assert meta["has_file"] is True

    download = db_client.get(f"/api/tax/documents/{doc_id}/file")
    assert download.status_code == 200
    assert download.data == SYNTHETIC_PDF
    assert hashlib.sha256(download.data).hexdigest() == digest
    assert "example-3921.pdf" in download.headers.get("Content-Disposition", "")


def test_upload_rejects_oversize(db_client, monkeypatch):
    monkeypatch.setattr("app.services.tax.MAX_TAX_FILE_BYTES", 16)
    _seed_year(db_client, 2026)
    created = db_client.post(
        "/api/tax/years/2026/documents",
        json={"form_type": "W-2", "issuer": "Example Corp"},
    )
    doc_id = created.get_json()["document"]["id"]
    res = db_client.put(
        f"/api/tax/documents/{doc_id}/file",
        data={"file": (BytesIO(b"x" * 32), "too-big.bin")},
        content_type="multipart/form-data",
    )
    assert res.status_code == 400
    assert "exceeds" in res.get_json()["error"].lower()


def test_readiness_helper_counts(db_app):
    with db_app.app_context():
        docs = [
            TaxDocument(status="received"),
            TaxDocument(status="expected"),
            TaxDocument(status="available_in_portal"),
            TaxDocument(status="not_needed"),
        ]
        ready = document_readiness(docs)
        assert ready == {"in_hand": 1, "expected": 3, "missing": 2, "total": 4}


def test_tax_endpoints_require_auth(app_factory):
    client = app_factory(APP_PASSWORD="s3cret").test_client()
    paths = [
        ("GET", "/api/tax/overview"),
        ("GET", "/api/tax/years"),
        ("GET", "/api/tax/years/2026"),
        ("PUT", "/api/tax/years/2026"),
        ("POST", "/api/tax/years"),
        ("POST", "/api/tax/years/2026/documents"),
        ("PATCH", "/api/tax/documents/1"),
        ("PUT", "/api/tax/documents/1/file"),
        ("GET", "/api/tax/documents/1/file"),
        ("DELETE", "/api/tax/documents/1"),
        ("POST", "/api/tax/years/2026/items"),
        ("PUT", "/api/tax/items/1"),
        ("DELETE", "/api/tax/items/1"),
        ("POST", "/api/tax/years/2026/exercises"),
        ("PUT", "/api/tax/exercises/1"),
        ("DELETE", "/api/tax/exercises/1"),
    ]
    for method, path in paths:
        res = client.open(path, method=method)
        assert res.status_code == 401, (method, path, res.status_code)
        assert res.get_json()["error"] == "unauthorized"


def test_tax_writes_succeed_after_json_login(app_factory, monkeypatch):
    monkeypatch.setattr("app.services.ingest.refresh_marts_for_user", lambda uid: {"ok": True})
    monkeypatch.setattr("app.services.disconnect.refresh_marts_for_user", lambda uid: {"ok": True})
    from app import create_app
    from app.config import Config
    from app.services.bootstrap import ensure_default_user

    class Gated(Config):
        TESTING = True
        SECRET_KEY = "test-secret-key-not-for-production"
        APP_PASSWORD = "s3cret"
        STATIC_FOLDER = ""
        SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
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
        PLAID_CLIENT_ID = "test"
        PLAID_SECRET = "test"

    app = create_app(Gated)
    with app.app_context():
        db.create_all()
        ensure_default_user()
        app.config["_DEFAULT_USER_READY"] = True
        client = app.test_client()
        denied = client.put("/api/tax/years/2026", json={"status": "preparing"})
        assert denied.status_code == 401
        login = client.post("/login", json={"password": "s3cret"})
        assert login.status_code == 200
        assert login.get_json()["ok"] is True
        created = client.put(
            "/api/tax/years/2026",
            json={"status": "preparing", "filing_method": "TurboTax", "states": ["CA"]},
        )
        assert created.status_code == 200, created.get_json()
        assert created.get_json()["year"]["year"] == 2026
        db.session.remove()
        db.drop_all()
