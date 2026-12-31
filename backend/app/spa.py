"""Serve the built Vite SPA from STATIC_FOLDER (production single-container)."""

from __future__ import annotations

import mimetypes
from pathlib import Path

from flask import Flask, abort, current_app, send_from_directory


def _static_root() -> Path | None:
    raw = (current_app.config.get("STATIC_FOLDER") or "").strip()
    if not raw:
        return None
    root = Path(raw)
    if not root.is_dir() or not (root / "index.html").is_file():
        return None
    return root


def init_spa(app: Flask) -> None:
    """Register SPA asset + fallback routes when a built frontend is present."""

    @app.get("/")
    def spa_index():
        root = _static_root()
        if root is None:
            abort(404)
        return send_from_directory(root, "index.html")

    @app.get("/<path:path>")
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
            # Explicit MIME for JS modules helps some proxies.
            mime, _ = mimetypes.guess_type(str(candidate))
            return send_from_directory(root, path, mimetype=mime)

        # Client-side router fallback
        return send_from_directory(root, "index.html")
