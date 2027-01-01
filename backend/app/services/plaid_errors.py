"""Parse Plaid API errors into UI-safe messages and reconnect flags."""

from __future__ import annotations

import json
import re
from typing import Any

# User must complete Link update-mode to repair these.
RECONNECT_ERROR_CODES = frozenset(
    {
        "ITEM_LOGIN_REQUIRED",
        "PENDING_EXPIRATION",
        "PENDING_DISCONNECT",
        "NEW_ACCOUNTS_AVAILABLE",
        "ACCESS_NOT_GRANTED",
        "ADDITIONAL_CONSENT_REQUIRED",
        "ITEM_LOCKED",
        "USER_PERMISSION_REVOKED",
        "USER_SETUP_REQUIRED",
    }
)

# Product is not on this Item (e.g. transactions on a 401k). Do not fail the whole sync.
OPTIONAL_PRODUCT_ERROR_CODES = frozenset(
    {
        "PRODUCTS_NOT_SUPPORTED",
        "INVALID_PRODUCT",
        "PRODUCT_NOT_READY",
        "PRODUCT_NOT_ENABLED",
        "ITEM_PRODUCT_NOT_READY",
        "NO_ACCOUNTS",
    }
)

ACCOUNT_SELECTION_ERROR_CODES = frozenset({"NEW_ACCOUNTS_AVAILABLE"})

_USER_MESSAGES = {
    "ITEM_LOGIN_REQUIRED": (
        "This institution needs you to sign in again (password, MFA, or a required action changed). "
        "Use Reconnect to restore it — existing accounts and history are kept."
    ),
    "PENDING_EXPIRATION": (
        "Access to this institution expires soon. Use Reconnect to renew it without losing history."
    ),
    "PENDING_DISCONNECT": (
        "Access to this institution expires soon. Use Reconnect to renew it without losing history."
    ),
    "NEW_ACCOUNTS_AVAILABLE": (
        "This institution has new accounts. Use Reconnect to add them to the existing connection."
    ),
    "ACCESS_NOT_GRANTED": (
        "This institution needs additional permissions. Use Reconnect to grant access."
    ),
    "ADDITIONAL_CONSENT_REQUIRED": (
        "This institution needs updated consent. Use Reconnect to continue."
    ),
    "ITEM_LOCKED": (
        "This institution locked the connection. Use Reconnect after unlocking it at the bank."
    ),
    "USER_PERMISSION_REVOKED": (
        "Access was revoked at the institution. Use Reconnect to restore it without losing history."
    ),
    "USER_SETUP_REQUIRED": (
        "This institution needs a setup step on its website. Finish that, then use Reconnect."
    ),
    "ITEM_NOT_FOUND": "This connection is no longer valid at Plaid. Disconnect it and keep history, or link it again.",
    "INVALID_ACCESS_TOKEN": "The stored access token is invalid. Use Reconnect or disconnect and keep history.",
    "RATE_LIMIT_EXCEEDED": "Plaid rate-limited this request. Try Sync again in a few minutes.",
    "INTERNAL_SERVER_ERROR": "Plaid had a temporary error. Try Sync again.",
    "INSTITUTION_DOWN": "The institution is temporarily unavailable. Try Sync again later.",
    "INSTITUTION_NOT_RESPONDING": "The institution is not responding. Try Sync again later.",
    "INSTITUTION_NO_LONGER_SUPPORTED": "Plaid no longer supports this institution.",
}

_ERROR_CODE_RE = re.compile(
    r"['\"]error_code['\"]\s*:\s*['\"]([A-Z0-9_]+)['\"]",
    re.IGNORECASE,
)
_JSON_BLOB_RE = re.compile(r"\{[^{}]*['\"]error_code['\"][^{}]*\}", re.IGNORECASE | re.DOTALL)


def extract_error_code_from_text(text: str | None) -> str | None:
    if not text:
        return None
    match = _ERROR_CODE_RE.search(text)
    return match.group(1).upper() if match else None


def _json_from_dump(text: str) -> dict:
    match = _JSON_BLOB_RE.search(text)
    if not match:
        return {}
    blob = match.group(0)
    try:
        return json.loads(blob)
    except json.JSONDecodeError:
        try:
            return json.loads(blob.replace("'", '"').replace("None", "null"))
        except json.JSONDecodeError:
            return {}


def _body_from_exc(exc: Any) -> dict:
    body = getattr(exc, "body", None)
    if body is None:
        return {}
    if isinstance(body, bytes):
        body = body.decode("utf-8", errors="replace")
    if isinstance(body, dict):
        return body
    if isinstance(body, str):
        try:
            parsed = json.loads(body)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return _json_from_dump(body)
    return {}


def parse_plaid_error(source: Any) -> dict:
    """Normalize an exception, dict, or stored dump into a UI-safe error dict."""
    error_code = None
    error_message = None
    error_type = None
    display_message = None
    request_id = None

    body: dict = {}
    if isinstance(source, dict):
        body = source
    elif source is not None:
        body = _body_from_exc(source)
        if not body:
            body = _json_from_dump(str(source))

    if body:
        error_code = body.get("error_code") or error_code
        error_message = body.get("error_message")
        error_type = body.get("error_type")
        display_message = body.get("display_message")
        request_id = body.get("request_id")

    if not error_code:
        error_code = extract_error_code_from_text(str(source) if source is not None else "")

    if isinstance(error_code, str):
        error_code = error_code.upper()
    else:
        error_code = None

    user_message = _user_message(error_code, display_message, error_message, source)
    return {
        "error_code": error_code,
        "error_type": error_type,
        "error_message": error_message,
        "display_message": display_message,
        "request_id": request_id,
        "user_message": user_message,
    }


def _looks_like_http_dump(text: str) -> bool:
    lowered = text.lower()
    return "httpheaderdict" in lowered or "http response body" in lowered or "status code:" in lowered


def _user_message(
    error_code: str | None,
    display_message: str | None,
    error_message: str | None,
    source: Any,
) -> str:
    if error_code and error_code in _USER_MESSAGES:
        return _USER_MESSAGES[error_code]
    if display_message:
        return str(display_message)
    if error_message:
        text = str(error_message).strip()
        if text:
            return text[0].upper() + text[1:] if len(text) > 1 else text.upper()
    raw = "" if source is None else str(source).strip()
    if not raw:
        return "Sync failed. Try again."
    if _looks_like_http_dump(raw):
        return "Sync failed. Try again, or use Reconnect if this institution needs a sign-in."
    if len(raw) > 280:
        return raw[:277] + "…"
    return raw


def item_error_code(item: Any) -> str | None:
    code = getattr(item, "error_code", None)
    if code:
        return str(code).upper()
    return extract_error_code_from_text(getattr(item, "error", None))


def item_needs_reconnect(item: Any) -> bool:
    if getattr(item, "status", None) == "disconnected":
        return False
    return item_error_code(item) in RECONNECT_ERROR_CODES


def item_needs_account_selection(item: Any) -> bool:
    return item_error_code(item) in ACCOUNT_SELECTION_ERROR_CODES


def friendly_error_for_item(item: Any) -> str | None:
    if not getattr(item, "error", None) and not getattr(item, "error_code", None):
        return None
    if getattr(item, "error_code", None) and not getattr(item, "error", None):
        return _USER_MESSAGES.get(str(item.error_code).upper(), str(item.error_code))
    parsed = parse_plaid_error(item.error)
    if item.error_code and not parsed.get("error_code"):
        parsed = parse_plaid_error({"error_code": item.error_code, "error_message": item.error})
    return parsed["user_message"]


def is_optional_product_error(source: Any) -> bool:
    return parse_plaid_error(source)["error_code"] in OPTIONAL_PRODUCT_ERROR_CODES


def is_reconnect_error(source: Any) -> bool:
    return parse_plaid_error(source)["error_code"] in RECONNECT_ERROR_CODES
