"""BASE_PATH helpers.

The Tailscale proxy passes the prefix through (PATH is /money/...) and also sets
X-Forwarded-Prefix. Flask routes are mounted at BASE_PATH; ProxyFix must not also
apply x_prefix or url_for would double it.
"""

from __future__ import annotations

from urllib.parse import urlparse

from flask import current_app, has_app_context, has_request_context, request


def normalize_base_path(raw: str | None) -> str:
    value = (raw or "").strip()
    if not value or value == "/":
        return ""
    if not value.startswith("/"):
        value = "/" + value
    return value.rstrip("/")


def base_path() -> str:
    if not has_app_context():
        return ""
    return current_app.config.get("BASE_PATH") or ""


def join_base(path: str = "/") -> str:
    """Prefix a root-relative path with BASE_PATH. ``path`` should start with /."""
    prefix = base_path()
    if not path:
        path = "/"
    if not path.startswith("/"):
        path = "/" + path
    if prefix and (path == prefix or path.startswith(prefix + "/")):
        return path
    return f"{prefix}{path}"


def public_origin() -> str:
    """Scheme + host from the current request (ProxyFix proto/host). No path prefix."""
    if not has_request_context():
        return ""
    return request.host_url.rstrip("/")


def public_url(path: str = "/") -> str:
    origin = public_origin()
    return f"{origin}{join_base(path)}"


def plaid_redirect_uri() -> str | None:
    explicit = current_app.config.get("PLAID_REDIRECT_URI")
    if explicit:
        return explicit
    prefix = base_path()
    origin = public_origin()
    if origin and prefix:
        return f"{origin}{prefix}/"
    return None


def plaid_webhook_url() -> str | None:
    explicit = current_app.config.get("PLAID_WEBHOOK_URL")
    if explicit:
        return explicit
    prefix = base_path()
    origin = public_origin()
    if origin and prefix:
        return f"{origin}{join_base('/api/sync/webhook')}"
    return None


def is_open_health_path(path: str) -> bool:
    prefix = base_path()
    allowed = {"/health"}
    if prefix:
        allowed.add(f"{prefix}/health")
    return path in allowed


def is_api_path(path: str) -> bool:
    prefix = base_path()
    if path == "/api" or path.startswith("/api/"):
        return True
    return bool(prefix) and (path == f"{prefix}/api" or path.startswith(f"{prefix}/api/"))


def is_webhook_path(path: str) -> bool:
    return path in {"/api/sync/webhook", join_base("/api/sync/webhook")}


def safe_next_url(raw: str | None) -> str:
    prefix = base_path()
    default = f"{prefix}/" if prefix else "/"
    if not raw:
        return default
    parsed = urlparse(raw)
    if parsed.scheme or parsed.netloc:
        return default
    if not raw.startswith("/") or raw.startswith("//"):
        return default
    if prefix and raw != prefix and not raw.startswith(prefix + "/"):
        return default
    return raw
