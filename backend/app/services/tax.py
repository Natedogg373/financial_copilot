"""Tax-year composition: readiness, deadlines, and JSON shapes. No real taxpayer data."""

from __future__ import annotations

import hashlib
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from app.extensions import db
from app.models.tax import (
    MAX_TAX_FILE_BYTES,
    TAX_DOC_KINDS,
    TAX_DOC_STATUSES,
    TAX_ITEM_KINDS,
    TAX_ITEM_SEVERITIES,
    TAX_ITEM_STATUSES,
    TAX_YEAR_STATUSES,
    TaxDocument,
    TaxIsoExercise,
    TaxItem,
    TaxYear,
)

SEVERITY_RANK = {"important": 0, "watch": 1, "info": 2}


def federal_deadline(tax_year: int) -> date:
    """Federal individual deadline: April 15 of the following year, next weekday if weekend."""
    d = date(tax_year + 1, 4, 15)
    if d.weekday() == 5:
        return d + timedelta(days=2)
    if d.weekday() == 6:
        return d + timedelta(days=1)
    return d


def default_prep_year(today: date | None = None) -> int:
    today = today or date.today()
    prior = today.year - 1
    if today <= federal_deadline(prior):
        return prior
    return today.year


def bargain_element(shares: Decimal | float, strike: Decimal | float, fmv: Decimal | float) -> float:
    return float(Decimal(str(shares)) * (Decimal(str(fmv)) - Decimal(str(strike))))


def _doc_kind(doc: TaxDocument) -> str:
    return (getattr(doc, "kind", None) or "form").strip().lower() or "form"


def counts_as_form(doc: TaxDocument) -> bool:
    """Readiness only counts tax forms, not supporting docs or filing confirmations."""
    return _doc_kind(doc) == "form" and doc.status != "not_needed"


def document_readiness(documents: list[TaxDocument]) -> dict[str, int]:
    forms = [d for d in documents if _doc_kind(d) == "form"]
    needed = [d for d in documents if counts_as_form(d)]
    in_hand = [d for d in needed if d.status == "received"]
    missing = [d for d in needed if d.status != "received"]
    return {
        "in_hand": len(in_hand),
        "expected": len(needed),
        "missing": len(missing),
        "total": len(forms),
    }


def is_prep_layout(year: int, status: str | None, years: list[int], today: date | None = None) -> bool:
    """Prep view for the calendar filing year, or the latest year still marked preparing."""
    calendar = default_prep_year(today)
    status = (status or "unknown").strip().lower()
    if status in {"not_tracked"}:
        status = "unknown"
    latest = max(years) if years else calendar
    if year == calendar and status not in {"filed", "accepted", "amended"}:
        return True
    if status == "preparing" and year == latest:
        return True
    return False


def _dec(value) -> float | None:
    if value is None:
        return None
    return float(value)


def _date(value: date | None) -> str | None:
    return value.isoformat() if value else None


def year_dict(row: TaxYear) -> dict[str, Any]:
    return {
        "id": row.id,
        "year": row.year,
        "status": row.status,
        "filing_method": row.filing_method,
        "states": row.states or [],
        "filed_date": _date(row.filed_date),
        "accepted_date": _date(row.accepted_date),
        "refund_or_owed": _dec(row.refund_or_owed),
        "refund_or_owed_confirmed": True
        if getattr(row, "refund_or_owed_confirmed", None) is None
        else bool(row.refund_or_owed_confirmed),
        "notes": row.notes,
        "deadline": federal_deadline(row.year).isoformat(),
    }


def document_dict(row: TaxDocument, *, include_file_meta: bool = True) -> dict[str, Any]:
    payload = {
        "id": row.id,
        "year": row.year,
        "form_type": row.form_type,
        "kind": _doc_kind(row),
        "is_supporting": _doc_kind(row) == "supporting",
        "issuer": row.issuer,
        "account_hint": row.account_hint,
        "status": row.status,
        "expected_by": _date(row.expected_by),
        "received_date": _date(row.received_date),
        "key_amounts": row.key_amounts or {},
        "source": row.source,
        "notes": row.notes,
        "has_file": bool(row.sha256),
    }
    if include_file_meta:
        payload.update(
            {
                "filename": row.filename,
                "mime": row.mime,
                "sha256": row.sha256,
                "size": row.size,
            }
        )
    return payload


def item_dict(row: TaxItem) -> dict[str, Any]:
    return {
        "id": row.id,
        "year": row.year,
        "kind": row.kind,
        "title": row.title,
        "detail": row.detail,
        "amount": _dec(row.amount),
        "severity": row.severity,
        "status": row.status,
        "sort_order": row.sort_order,
    }


def exercise_dict(row: TaxIsoExercise) -> dict[str, Any]:
    element = bargain_element(row.shares, row.strike, row.fmv)
    return {
        "id": row.id,
        "year": row.year,
        "exercised_on": _date(row.exercised_on),
        "grant": row.grant,
        "shares": _dec(row.shares),
        "strike": _dec(row.strike),
        "fmv": _dec(row.fmv),
        "bargain_element": element,
        "notes": row.notes,
    }


def year_overview_row(user_id: int, year: int, year_row: TaxYear | None) -> dict[str, Any]:
    docs = TaxDocument.query.filter_by(user_id=user_id, year=year).all()
    ready = document_readiness(docs)
    payload = {
        "year": year,
        "status": year_row.status if year_row else "unknown",
        "filing_method": year_row.filing_method if year_row else None,
        "accepted_date": _date(year_row.accepted_date) if year_row else None,
        "filed_date": _date(year_row.filed_date) if year_row else None,
        "refund_or_owed": _dec(year_row.refund_or_owed) if year_row else None,
        "refund_or_owed_confirmed": (
            True
            if year_row is None or getattr(year_row, "refund_or_owed_confirmed", None) is None
            else bool(year_row.refund_or_owed_confirmed)
        ),
        "states": (year_row.states or []) if year_row else [],
        "deadline": federal_deadline(year).isoformat(),
        "readiness": ready,
        "missing_docs": ready["missing"] > 0,
        "document_count": ready["total"],
    }
    return payload


def list_archive(user_id: int) -> list[dict[str, Any]]:
    years = TaxYear.query.filter_by(user_id=user_id).order_by(TaxYear.year.desc()).all()
    doc_years = {
        y
        for (y,) in db.session.query(TaxDocument.year)
        .filter_by(user_id=user_id)
        .distinct()
        .all()
    }
    by_year = {row.year: row for row in years}
    all_years = sorted(set(by_year) | doc_years, reverse=True)
    rows = [year_overview_row(user_id, y, by_year.get(y)) for y in all_years]
    for row in rows:
        row["is_prep_year"] = is_prep_layout(row["year"], row["status"], all_years)
    return rows


def _user_years(user_id: int) -> list[int]:
    years = {row.year for row in TaxYear.query.filter_by(user_id=user_id).all()}
    years |= {
        y
        for (y,) in db.session.query(TaxDocument.year).filter_by(user_id=user_id).distinct().all()
    }
    return sorted(years)


def compose_year(user_id: int, year: int) -> dict[str, Any] | None:
    row = TaxYear.query.filter_by(user_id=user_id, year=year).first()
    docs = (
        TaxDocument.query.filter_by(user_id=user_id, year=year)
        .order_by(TaxDocument.form_type, TaxDocument.id)
        .all()
    )
    items = (
        TaxItem.query.filter_by(user_id=user_id, year=year)
        .order_by(TaxItem.sort_order, TaxItem.id)
        .all()
    )
    exercises = (
        TaxIsoExercise.query.filter_by(user_id=user_id, year=year)
        .order_by(TaxIsoExercise.exercised_on, TaxIsoExercise.id)
        .all()
    )
    if row is None and not docs and not items and not exercises:
        return None

    exercise_payloads = [exercise_dict(e) for e in exercises]
    bargain_total = sum(e["bargain_element"] for e in exercise_payloads)
    ready = document_readiness(docs)
    deadline = federal_deadline(year)
    today = date.today()
    grouped = {
        "expected": [],
        "available_in_portal": [],
        "received": [],
        "not_needed": [],
    }
    by_kind = {k: [] for k in TAX_DOC_KINDS}
    for doc in docs:
        payload = document_dict(doc)
        grouped.setdefault(doc.status, []).append(payload)
        by_kind.setdefault(_doc_kind(doc), []).append(payload)

    matters = [
        item_dict(i)
        for i in items
        if i.kind != "question" and i.status != "resolved"
    ]
    matters.sort(key=lambda i: (SEVERITY_RANK.get(i["severity"], 9), i["sort_order"], i["id"]))
    resolved = [
        item_dict(i)
        for i in items
        if i.kind != "question" and i.status == "resolved"
    ]
    resolved.sort(key=lambda i: (SEVERITY_RANK.get(i["severity"], 9), i["sort_order"], i["id"]))
    questions = [item_dict(i) for i in items if i.kind == "question" and i.status == "open"]
    status = row.status if row else "unknown"
    year_nums = _user_years(user_id) or [year]
    year_payload = year_dict(row) if row else {
        "id": None,
        "year": year,
        "status": "unknown",
        "filing_method": None,
        "states": [],
        "filed_date": None,
        "accepted_date": None,
        "refund_or_owed": None,
        "refund_or_owed_confirmed": True,
        "notes": None,
        "deadline": deadline.isoformat(),
    }

    return {
        "year": year_payload,
        "deadline": deadline.isoformat(),
        "days_until_deadline": (deadline - today).days,
        "is_prep_year": is_prep_layout(year, status, year_nums, today),
        "readiness": ready,
        "documents": [document_dict(d) for d in docs],
        "documents_by_status": grouped,
        "documents_by_kind": by_kind,
        "items": [item_dict(i) for i in items],
        "matters": matters,
        "resolved": resolved,
        "questions": questions,
        "exercises": exercise_payloads,
        "bargain_element_total": bargain_total,
    }


def compose_overview(user_id: int) -> dict[str, Any]:
    archive = list_archive(user_id)
    calendar = default_prep_year()
    year_nums = [row["year"] for row in archive] or [calendar]
    prep_candidates = [
        row["year"] for row in archive if is_prep_layout(row["year"], row["status"], year_nums)
    ]
    prep = max(prep_candidates) if prep_candidates else calendar
    return {
        "prep_year": prep,
        "deadline": federal_deadline(prep).isoformat(),
        "days_until_deadline": (federal_deadline(prep) - date.today()).days,
        "years": archive,
    }


def _parse_date(value, field: str) -> date | None:
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError as exc:
        raise ValueError(f"Invalid {field}") from exc


def _parse_decimal(value, field: str, *, required: bool = False) -> Decimal | None:
    if value in (None, ""):
        if required:
            raise ValueError(f"{field} is required")
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid {field}") from exc


def _parse_bool(value, field: str) -> bool | None:
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        return value
    s = str(value).strip().lower()
    if s in {"1", "true", "yes", "on"}:
        return True
    if s in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"Invalid {field}")


def _normalize_year_status(status: str) -> str:
    status = status.strip().lower()
    if status == "not_tracked":
        return "unknown"
    return status


def _normalize_doc_kind(payload: dict, current: str | None = None) -> str | None:
    if "kind" in payload and payload.get("kind") not in (None, ""):
        kind = str(payload["kind"]).strip().lower()
    elif "is_supporting" in payload:
        flag = _parse_bool(payload.get("is_supporting"), "is_supporting")
        if flag is True:
            kind = "supporting"
        elif flag is False:
            kind = current or "form"
        else:
            return current
    else:
        return current
    if kind not in TAX_DOC_KINDS:
        raise ValueError("kind must be form|supporting|filing_confirmation")
    return kind


def _parse_states(payload: dict) -> list[str] | None:
    if "states" in payload:
        raw = payload.get("states")
        if raw is None or raw == "":
            return []
        if isinstance(raw, str):
            return [p.strip().upper() for p in raw.split(",") if p.strip()]
        if isinstance(raw, list):
            return [str(p).strip().upper() for p in raw if str(p).strip()]
        raise ValueError("states must be a list or comma-separated string")
    if "state" in payload and payload.get("state"):
        return [str(payload["state"]).strip().upper()]
    return None


def upsert_year(user_id: int, year: int, payload: dict) -> TaxYear:
    if year < 1980 or year > 2200:
        raise ValueError("year is out of range")
    row = TaxYear.query.filter_by(user_id=user_id, year=year).first()
    if not row:
        row = TaxYear(user_id=user_id, year=year, status="preparing")
        db.session.add(row)
    if "status" in payload and payload["status"]:
        status = _normalize_year_status(str(payload["status"]))
        if status not in TAX_YEAR_STATUSES:
            raise ValueError("status must be preparing|filed|accepted|amended|unknown")
        row.status = status
    if "filing_method" in payload:
        val = payload.get("filing_method")
        row.filing_method = str(val).strip() if val else None
    states = _parse_states(payload)
    if states is not None:
        row.states = states
    if "filed_date" in payload:
        row.filed_date = _parse_date(payload.get("filed_date"), "filed_date")
    if "accepted_date" in payload:
        row.accepted_date = _parse_date(payload.get("accepted_date"), "accepted_date")
    if "refund_or_owed" in payload:
        row.refund_or_owed = _parse_decimal(payload.get("refund_or_owed"), "refund_or_owed")
    if "refund_or_owed_confirmed" in payload:
        confirmed = _parse_bool(payload.get("refund_or_owed_confirmed"), "refund_or_owed_confirmed")
        if confirmed is not None:
            row.refund_or_owed_confirmed = confirmed
    if "notes" in payload:
        notes = payload.get("notes")
        row.notes = str(notes).strip() if notes else None
    db.session.commit()
    return row


def attach_file(doc: TaxDocument, data: bytes, filename: str, mime: str | None) -> None:
    if len(data) > MAX_TAX_FILE_BYTES:
        raise ValueError("File exceeds 25 MB cap")
    if not data:
        raise ValueError("Empty file")
    doc.file_bytes = data
    doc.filename = (filename or "document").strip() or "document"
    doc.mime = (mime or "application/octet-stream").split(";")[0].strip()[:128]
    doc.sha256 = hashlib.sha256(data).hexdigest()
    doc.size = len(data)
    if doc.status in {"expected", "available_in_portal"}:
        doc.status = "received"
        doc.received_date = doc.received_date or date.today()


def upsert_document(user_id: int, year: int, payload: dict, doc: TaxDocument | None = None) -> TaxDocument:
    if year < 1980 or year > 2200:
        raise ValueError("year is out of range")
    created = False
    if doc is None:
        form_type = (payload.get("form_type") or "").strip()
        if not form_type:
            raise ValueError("form_type is required")
        doc = TaxDocument(user_id=user_id, year=year, form_type=form_type[:64], status="expected")
        created = True
        db.session.add(doc)
    elif "form_type" in payload and payload.get("form_type"):
        doc.form_type = str(payload["form_type"]).strip()[:64]
    kind = _normalize_doc_kind(payload, current=doc.kind if not created else None)
    if created and kind is None:
        kind = "form"
    if kind is not None:
        doc.kind = kind
    if "issuer" in payload:
        val = payload.get("issuer")
        doc.issuer = str(val).strip()[:255] if val else None
    if "account_hint" in payload:
        val = payload.get("account_hint")
        doc.account_hint = str(val).strip()[:64] if val else None
    if "status" in payload and payload.get("status"):
        status = str(payload["status"]).strip().lower()
        if status not in TAX_DOC_STATUSES:
            raise ValueError("status must be expected|available_in_portal|received|not_needed")
        transitioning = doc.status != status
        doc.status = status
        # Stamp today only when marking an existing form received, not on create.
        if status == "received" and not doc.received_date and not created and transitioning:
            doc.received_date = date.today()
    if "expected_by" in payload:
        doc.expected_by = _parse_date(payload.get("expected_by"), "expected_by")
    if "received_date" in payload:
        doc.received_date = _parse_date(payload.get("received_date"), "received_date")
    if "key_amounts" in payload:
        raw = payload.get("key_amounts")
        if raw in (None, ""):
            doc.key_amounts = None
        elif isinstance(raw, dict):
            doc.key_amounts = raw
        else:
            raise ValueError("key_amounts must be an object")
    if "source" in payload:
        val = payload.get("source")
        doc.source = str(val).strip()[:255] if val else None
    if "notes" in payload:
        val = payload.get("notes")
        doc.notes = str(val).strip() if val else None
    db.session.commit()
    return doc


def upsert_item(user_id: int, year: int, payload: dict, item: TaxItem | None = None) -> TaxItem:
    kind = str(payload.get("kind") or (item.kind if item else "")).strip().lower()
    if kind not in TAX_ITEM_KINDS:
        raise ValueError("kind must be issue|action|question|carryover")
    title = (payload.get("title") or (item.title if item else "")).strip()
    if not title:
        raise ValueError("title is required")
    if item is None:
        item = TaxItem(user_id=user_id, year=year, kind=kind, title=title[:255])
        db.session.add(item)
    else:
        item.kind = kind
        item.title = title[:255]
    if "detail" in payload:
        val = payload.get("detail")
        item.detail = str(val) if val else None
    if "amount" in payload:
        item.amount = _parse_decimal(payload.get("amount"), "amount")
    if "severity" in payload and payload.get("severity"):
        sev = str(payload["severity"]).strip().lower()
        if sev not in TAX_ITEM_SEVERITIES:
            raise ValueError("severity must be info|watch|important")
        item.severity = sev
    if "status" in payload and payload.get("status"):
        st = str(payload["status"]).strip().lower()
        if st not in TAX_ITEM_STATUSES:
            raise ValueError("status must be open|resolved")
        item.status = st
    if "sort_order" in payload and payload.get("sort_order") is not None:
        item.sort_order = int(payload["sort_order"])
    db.session.commit()
    return item


def upsert_exercise(user_id: int, year: int, payload: dict, row: TaxIsoExercise | None = None) -> TaxIsoExercise:
    grant = (payload.get("grant") or (row.grant if row else "")).strip()
    if not grant:
        raise ValueError("grant is required")
    exercised = payload.get("exercised_on") or payload.get("date")
    if row is None and not exercised:
        raise ValueError("exercised_on is required")
    shares = _parse_decimal(payload.get("shares"), "shares", required=row is None)
    strike = _parse_decimal(payload.get("strike"), "strike", required=row is None)
    fmv = _parse_decimal(payload.get("fmv"), "fmv", required=row is None)
    if row is None:
        row = TaxIsoExercise(
            user_id=user_id,
            year=year,
            exercised_on=_parse_date(exercised, "exercised_on"),
            grant=grant[:64],
            shares=shares,
            strike=strike,
            fmv=fmv,
        )
        db.session.add(row)
    else:
        row.grant = grant[:64]
        if exercised:
            row.exercised_on = _parse_date(exercised, "exercised_on")
        if shares is not None:
            row.shares = shares
        if strike is not None:
            row.strike = strike
        if fmv is not None:
            row.fmv = fmv
    if "notes" in payload:
        val = payload.get("notes")
        row.notes = str(val).strip() if val else None
    db.session.commit()
    return row
