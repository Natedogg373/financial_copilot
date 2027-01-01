"""Serve the built Vite SPA from STATIC_FOLDER (production single-container)."""

from __future__ import annotations

import mimetypes
from pathlib import Path

from flask import Flask, abort, current_app, redirect, send_from_directory


def _static_root() -> Path | None:
    raw = (current_app.config.get("STATIC_FOLDER") or "").strip()
    if not raw:
        return None
    root = Path(raw)
    if not root.is_dir() or not (root / "index.html").is_file():
        return None
    return root


def _index_response():
    root = _static_root()
    if root is None:
        abort(404)
    html = (root / "index.html").read_text(encoding="utf-8")
    prefix = current_app.config.get("BASE_PATH") or ""
    html = html.replace("%%BASE_PATH%%", prefix)
    return current_app.response_class(html, mimetype="text/html")


def init_spa(app: Flask) -> None:
    """Register SPA asset + fallback routes when a built frontend is present."""
    prefix = app.config.get("BASE_PATH") or ""

    def spa_index():
        return _index_response()

    def spa_redirect_slash():
        return redirect(f"{prefix}/", code=308)

    def spa_assets_or_fallback(path: str):
        # API and auth routes are registered with more specific rules / blueprints.
        if path == "api" or path.startswith("api/"):
            abort(404)
        if path in {"health", "login", "logout"} or path.startswith("health/"):
            abort(404)

        root = _static_root()
        if root is None:
            abort(404)

        candidate = root / path
        try:
            candidate.resolve().relative_to(root.resolve())
        except ValueError:
            abort(404)

        if candidate.is_file():
            mime, _ = mimetypes.guess_type(str(candidate))
            return send_from_directory(root, path, mimetype=mime)

        return _index_response()

    if prefix:
        app.add_url_rule(prefix, endpoint="spa_prefix", view_func=spa_redirect_slash, methods=["GET"])
        app.add_url_rule(prefix + "/", endpoint="spa_index", view_func=spa_index, methods=["GET"])
        app.add_url_rule(
            prefix + "/<path:path>",
            endpoint="spa_assets",
            view_func=spa_assets_or_fallback,
            methods=["GET"],
        )
    else:
        app.add_url_rule("/", endpoint="spa_index", view_func=spa_index, methods=["GET"])
        app.add_url_rule(
            "/<path:path>",
            endpoint="spa_assets",
            view_func=spa_assets_or_fallback,
            methods=["GET"],
        )
