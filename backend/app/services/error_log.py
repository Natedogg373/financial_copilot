"""Persist unhandled API exceptions so they can be read from the database."""

from __future__ import annotations

import logging
import traceback
from typing import Any

from flask import has_request_context, request

from app.extensions import db
from app.models import PlaidItem, RawPayload
from app.services.bootstrap import current_user_id

logger = logging.getLogger(__name__)


def persist_unhandled_exception(exc: BaseException) -> None:
    """Log a traceback and store it on raw.payloads with source 'error'.

    Rolls back a failed request transaction first so the insert can commit.
    Failures here are swallowed so they cannot mask the original JSON 500.
    """
    method = _req_method()
    path = _req_path()
    logger.exception("Unhandled API error on %s %s", method, path, exc_info=exc)
    try:
        db.session.rollback()
    except Exception:
        logger.exception("Failed to rollback session after unhandled error")
        return

    try:
        user_id = current_user_id()
        db.session.add(
            RawPayload(
                user_id=user_id,
                plaid_item_id=_plaid_item_id_from_request(),
                source="error",
                payload={
                    "path": path,
                    "method": method,
                    "error_type": type(exc).__name__,
                    "error": str(exc)[:2000],
                    "traceback": "".join(traceback.format_exception(exc)),
                },
            )
        )
        db.session.commit()
    except Exception:
        db.session.rollback()
        logger.exception("Failed to persist unhandled error payload")


def _req_path() -> str:
    if has_request_context():
        return request.path
    return ""


def _req_method() -> str:
    if has_request_context():
        return request.method
    return ""


def _plaid_item_id_from_request() -> str | None:
    if not has_request_context():
        return None
    args: dict[str, Any] = request.view_args or {}
    pk = args.get("item_id")
    if pk is None:
        return None
    try:
        item = db.session.get(PlaidItem, int(pk))
    except Exception:
        return None
    if item is not None:
        return item.plaid_item_id
    return None
