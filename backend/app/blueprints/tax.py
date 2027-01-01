from __future__ import annotations

import json
from io import BytesIO

from flask import Blueprint, jsonify, request, send_file

from app.extensions import db
from app.models.tax import TaxDocument, TaxIsoExercise, TaxItem
from app.services.bootstrap import current_user_id
from app.services.tax import (
    compose_overview,
    compose_year,
    document_dict,
    exercise_dict,
    item_dict,
    upsert_document,
    upsert_exercise,
    upsert_item,
    upsert_year,
    year_dict,
    attach_file,
)

bp = Blueprint("tax", __name__)


def _json_error(message: str, status: int = 400):
    return jsonify({"error": message}), status


def _owned_doc(doc_id: int, user_id: int) -> TaxDocument | None:
    return TaxDocument.query.filter_by(id=doc_id, user_id=user_id).first()


def _owned_item(item_id: int, user_id: int) -> TaxItem | None:
    return TaxItem.query.filter_by(id=item_id, user_id=user_id).first()


def _owned_exercise(ex_id: int, user_id: int) -> TaxIsoExercise | None:
    return TaxIsoExercise.query.filter_by(id=ex_id, user_id=user_id).first()


def _body() -> dict:
    # Multipart/form-data with only fields (no file part) must still read request.form.
    if request.form or request.files:
        form = {k: v for k, v in request.form.items()}
        amounts = form.get("key_amounts")
        if amounts:
            try:
                form["key_amounts"] = json.loads(amounts)
            except json.JSONDecodeError as exc:
                raise ValueError("key_amounts must be JSON") from exc
        return form
    return request.get_json(silent=True) or {}


@bp.get("/overview")
def overview():
    return jsonify(compose_overview(current_user_id()))


@bp.get("/years")
def list_years():
    data = compose_overview(current_user_id())
    return jsonify({"years": data["years"], "prep_year": data["prep_year"]})


@bp.get("/years/<int:year>")
def get_year(year: int):
    payload = compose_year(current_user_id(), year)
    if payload is None:
        return _json_error("Year not found", 404)
    return jsonify(payload)


@bp.put("/years/<int:year>")
@bp.post("/years/<int:year>")
def put_year(year: int):
    try:
        body = _body()
        row = upsert_year(current_user_id(), year, body)
    except ValueError as exc:
        db.session.rollback()
        return _json_error(str(exc))
    return jsonify({"year": year_dict(row), "ok": True})


@bp.post("/years")
def create_year():
    body = request.get_json(silent=True) or {}
    if body.get("year") in (None, ""):
        return _json_error("year is required")
    try:
        row = upsert_year(current_user_id(), int(body["year"]), body)
    except (TypeError, ValueError) as exc:
        db.session.rollback()
        return _json_error(str(exc))
    return jsonify({"year": year_dict(row), "ok": True}), 201


@bp.post("/years/<int:year>/documents")
def create_document(year: int):
    user_id = current_user_id()
    try:
        body = _body()
        doc = upsert_document(user_id, year, body)
        upload = request.files.get("file")
        if upload and upload.filename:
            attach_file(doc, upload.read(), upload.filename, upload.mimetype)
            db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        return _json_error(str(exc))
    return jsonify({"document": document_dict(doc)}), 201


@bp.patch("/documents/<int:doc_id>")
@bp.put("/documents/<int:doc_id>")
def update_document(doc_id: int):
    user_id = current_user_id()
    doc = _owned_doc(doc_id, user_id)
    if not doc:
        return _json_error("Not found", 404)
    try:
        body = _body()
        doc = upsert_document(user_id, doc.year, body, doc=doc)
        upload = request.files.get("file")
        if upload and upload.filename:
            attach_file(doc, upload.read(), upload.filename, upload.mimetype)
            db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        return _json_error(str(exc))
    return jsonify({"document": document_dict(doc), "ok": True})


@bp.put("/documents/<int:doc_id>/file")
def upload_document_file(doc_id: int):
    user_id = current_user_id()
    doc = _owned_doc(doc_id, user_id)
    if not doc:
        return _json_error("Not found", 404)
    upload = request.files.get("file")
    if not upload or not upload.filename:
        return _json_error("file is required")
    try:
        attach_file(doc, upload.read(), upload.filename, upload.mimetype)
        db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        return _json_error(str(exc))
    return jsonify({"document": document_dict(doc), "ok": True})


@bp.get("/documents/<int:doc_id>/file")
def download_document_file(doc_id: int):
    doc = _owned_doc(doc_id, current_user_id())
    if not doc:
        return _json_error("Not found", 404)
    data = doc.file_bytes
    if not data:
        return _json_error("No file attached", 404)
    bio = BytesIO(data)
    return send_file(
        bio,
        mimetype=doc.mime or "application/octet-stream",
        as_attachment=True,
        download_name=doc.filename or "document",
        max_age=0,
    )


@bp.delete("/documents/<int:doc_id>")
def delete_document(doc_id: int):
    doc = _owned_doc(doc_id, current_user_id())
    if not doc:
        return _json_error("Not found", 404)
    db.session.delete(doc)
    db.session.commit()
    return jsonify({"ok": True})


@bp.post("/years/<int:year>/items")
def create_item(year: int):
    try:
        row = upsert_item(current_user_id(), year, request.get_json(silent=True) or {})
    except ValueError as exc:
        db.session.rollback()
        return _json_error(str(exc))
    return jsonify({"item": item_dict(row)}), 201


@bp.patch("/items/<int:item_id>")
@bp.put("/items/<int:item_id>")
def update_item(item_id: int):
    row = _owned_item(item_id, current_user_id())
    if not row:
        return _json_error("Not found", 404)
    try:
        row = upsert_item(row.user_id, row.year, request.get_json(silent=True) or {}, item=row)
    except ValueError as exc:
        db.session.rollback()
        return _json_error(str(exc))
    return jsonify({"item": item_dict(row), "ok": True})


@bp.delete("/items/<int:item_id>")
def delete_item(item_id: int):
    row = _owned_item(item_id, current_user_id())
    if not row:
        return _json_error("Not found", 404)
    db.session.delete(row)
    db.session.commit()
    return jsonify({"ok": True})


@bp.post("/years/<int:year>/exercises")
def create_exercise(year: int):
    try:
        row = upsert_exercise(current_user_id(), year, request.get_json(silent=True) or {})
    except ValueError as exc:
        db.session.rollback()
        return _json_error(str(exc))
    return jsonify({"exercise": exercise_dict(row)}), 201


@bp.patch("/exercises/<int:ex_id>")
@bp.put("/exercises/<int:ex_id>")
def update_exercise(ex_id: int):
    row = _owned_exercise(ex_id, current_user_id())
    if not row:
        return _json_error("Not found", 404)
    try:
        row = upsert_exercise(row.user_id, row.year, request.get_json(silent=True) or {}, row=row)
    except ValueError as exc:
        db.session.rollback()
        return _json_error(str(exc))
    return jsonify({"exercise": exercise_dict(row), "ok": True})


@bp.delete("/exercises/<int:ex_id>")
def delete_exercise(ex_id: int):
    row = _owned_exercise(ex_id, current_user_id())
    if not row:
        return _json_error("Not found", 404)
    db.session.delete(row)
    db.session.commit()
    return jsonify({"ok": True})
