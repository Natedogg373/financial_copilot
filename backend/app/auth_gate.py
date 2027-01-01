"""Optional shared-password gate for self-hosted (Coolify) deploys.

When APP_PASSWORD is unset, this module is a no-op and local docker-compose
/ Vite proxy flows keep working unchanged.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta

from flask import (
    Flask,
    jsonify,
    redirect,
    render_template_string,
    request,
    session,
    url_for,
)

from app.base_path import (
    is_api_path,
    is_open_health_path,
    is_webhook_path,
    safe_next_url,
)

_LOGIN_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <title>Sign in · Financial Copilot</title>
  <style>
    :root {
      --bg0: #0f1a14;
      --bg1: #1a2e22;
      --ink: #e8f0ea;
      --muted: #9bb0a3;
      --accent: #6fbf8a;
      --accent-ink: #0c1610;
      --danger: #e8a0a0;
      --field: #24362c;
      --ring: rgba(111, 191, 138, 0.45);
    }
    * { box-sizing: border-box; }
    html { max-width: 100%; }
    body {
      margin: 0;
      min-height: 100vh;
      min-height: 100dvh;
      font-family: "Iowan Old Style", "Palatino Linotype", Palatino, Georgia, serif;
      color: var(--ink);
      background:
        radial-gradient(1200px 600px at 10% -10%, #2a4a36 0%, transparent 55%),
        radial-gradient(900px 500px at 100% 0%, #1e3a2c 0%, transparent 50%),
        linear-gradient(165deg, var(--bg0), var(--bg1));
      display: grid;
      grid-template-rows: auto 1fr;
      padding: env(safe-area-inset-top, 0px) env(safe-area-inset-right, 0px)
        env(safe-area-inset-bottom, 0px) env(safe-area-inset-left, 0px);
    }
    .topbar {
      display: flex;
      align-items: center;
      width: min(100%, 22rem);
      max-width: calc(100% - 1.5rem);
      margin: 0.85rem auto 0;
      padding: 0 0.15rem;
    }
    .portfolio-link {
      display: inline-flex;
      align-items: center;
      min-height: 44px;
      padding: 0.35rem 0.15rem;
      color: var(--accent);
      font-family: "Segoe UI", system-ui, sans-serif;
      font-size: 0.92rem;
      font-weight: 600;
      letter-spacing: 0.01em;
      text-decoration: none;
      white-space: nowrap;
    }
    .portfolio-link:hover {
      text-decoration: underline;
      text-underline-offset: 0.18em;
    }
    .portfolio-link:focus-visible {
      outline: 2px solid var(--accent);
      outline-offset: 3px;
      border-radius: 0.25rem;
    }
    .login-shell {
      display: grid;
      place-items: center;
      padding: 1.5rem;
    }
    main {
      width: min(100%, 22rem);
    }
    .brand {
      font-size: 1.65rem;
      letter-spacing: -0.02em;
      margin: 0 0 0.35rem;
      font-weight: 600;
    }
    p {
      margin: 0 0 1.4rem;
      color: var(--muted);
      font-family: "Segoe UI", system-ui, sans-serif;
      font-size: 0.95rem;
      line-height: 1.45;
    }
    label {
      display: block;
      font-family: "Segoe UI", system-ui, sans-serif;
      font-size: 0.8rem;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      color: var(--muted);
      margin-bottom: 0.45rem;
    }
    input[type="password"] {
      width: 100%;
      min-height: 44px;
      border: 1px solid transparent;
      border-radius: 0.55rem;
      background: var(--field);
      color: var(--ink);
      padding: 0.85rem 0.95rem;
      font-size: 1rem;
      outline: none;
    }
    input[type="password"]:focus {
      border-color: var(--accent);
      box-shadow: 0 0 0 3px var(--ring);
    }
    button {
      margin-top: 1rem;
      width: 100%;
      min-height: 44px;
      border: 0;
      border-radius: 0.55rem;
      background: var(--accent);
      color: var(--accent-ink);
      font-family: "Segoe UI", system-ui, sans-serif;
      font-weight: 600;
      font-size: 0.95rem;
      padding: 0.85rem 1rem;
      cursor: pointer;
    }
    button:hover { filter: brightness(1.05); }
    .error {
      margin: 0 0 1rem;
      color: var(--danger);
      font-family: "Segoe UI", system-ui, sans-serif;
      font-size: 0.9rem;
    }
  </style>
</head>
<body>
  <div class="topbar">
    <a class="portfolio-link" href="/">← Portfolio</a>
  </div>
  <div class="login-shell">
    <main>
      <h1 class="brand">Financial Copilot</h1>
      <p>Enter the shared password to open this private instance.</p>
      {% if error %}<p class="error" role="alert">{{ error }}</p>{% endif %}
      <form method="post" action="{{ login_action }}" autocomplete="current-password">
        <input type="hidden" name="next" value="{{ next_url }}" />
        <label for="password">Password</label>
        <input id="password" name="password" type="password" required autofocus />
        <button type="submit">Sign in</button>
      </form>
    </main>
  </div>
</body>
</html>
"""


def password_matches(provided: str, expected: str) -> bool:
    """Constant-time password check (length-independent via SHA-256 digests)."""
    a = hashlib.sha256(provided.encode("utf-8")).digest()
    b = hashlib.sha256(expected.encode("utf-8")).digest()
    return hmac.compare_digest(a, b)


def _wants_json() -> bool:
    if is_api_path(request.path):
        return True
    best = request.accept_mimetypes.best
    return best == "application/json"


def init_password_gate(app: Flask) -> None:
    password = (app.config.get("APP_PASSWORD") or "").strip()
    if not password:
        return

    prefix = app.config.get("BASE_PATH") or ""
    login_action = f"{prefix}/login" if prefix else "/login"

    app.config["APP_PASSWORD"] = password
    app.config["SESSION_COOKIE_NAME"] = "fc_session"
    app.config["SESSION_COOKIE_PATH"] = prefix or "/"
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)
    # Secure is toggled per-request below based on HTTPS / X-Forwarded-Proto.

    from flask import Blueprint

    bp = Blueprint("auth_gate", __name__)

    @bp.get("/login")
    def login():
        if session.get("authenticated"):
            return redirect(safe_next_url(request.args.get("next")))
        return render_template_string(
            _LOGIN_HTML,
            error=None,
            next_url=safe_next_url(request.args.get("next")),
            login_action=login_action,
        )

    @bp.post("/login")
    def login_submit():
        json_body = request.get_json(silent=True) if request.is_json else None
        if json_body is not None:
            next_url = safe_next_url(json_body.get("next"))
            provided = str(json_body.get("password") or "")
        else:
            next_url = safe_next_url(request.form.get("next") or request.args.get("next"))
            provided = request.form.get("password") or ""
        if password_matches(provided, app.config["APP_PASSWORD"]):
            session.clear()
            session.permanent = True
            session["authenticated"] = True
            # Rotate session cookie value
            session["nonce"] = secrets.token_hex(16)
            if json_body is not None:
                return jsonify({"ok": True})
            return redirect(next_url)
        if json_body is not None:
            return jsonify({"error": "Incorrect password."}), 401
        return (
            render_template_string(
                _LOGIN_HTML,
                error="Incorrect password.",
                next_url=next_url,
                login_action=login_action,
            ),
            401,
        )

    @bp.route("/logout", methods=["GET", "POST"])
    def logout():
        session.clear()
        return redirect(url_for("auth_gate.login"))

    app.register_blueprint(bp, url_prefix=prefix or None)

    @app.before_request
    def _configure_secure_cookie():
        # Honor ProxyFix so TLS termination sets Secure correctly.
        app.config["SESSION_COOKIE_SECURE"] = bool(request.is_secure)

    @app.before_request
    def _enforce_password_gate():
        if request.method == "GET" and is_open_health_path(request.path):
            return None
        if request.method == "POST" and is_webhook_path(request.path):
            return None
        if request.endpoint and request.endpoint.startswith("auth_gate."):
            return None
        if session.get("authenticated"):
            return None
        if _wants_json():
            return jsonify({"error": "unauthorized"}), 401
        next_url = request.full_path if request.query_string else request.path
        if next_url.endswith("?"):
            next_url = next_url[:-1]
        return redirect(url_for("auth_gate.login", next=next_url))
