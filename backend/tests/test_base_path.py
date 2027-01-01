"""BASE_PATH='' keeps root URLs; BASE_PATH=/money mounts the app under /money."""

from unittest.mock import MagicMock, patch

from app.base_path import join_base, normalize_base_path, safe_next_url
from app.services import plaid_client


def test_normalize_base_path():
    assert normalize_base_path("") == ""
    assert normalize_base_path("/") == ""
    assert normalize_base_path("money") == "/money"
    assert normalize_base_path("/money/") == "/money"
    assert normalize_base_path("/money") == "/money"


def test_empty_base_path_keeps_root_routes(app_factory, tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text(
        "<html><body>spa %%BASE_PATH%%</body></html>", encoding="utf-8"
    )
    client = app_factory(
        APP_PASSWORD="s3cret",
        BASE_PATH="",
        STATIC_FOLDER=str(static),
    ).test_client()

    login = client.get("/login")
    assert login.status_code == 200
    assert b'href="/"' in login.data
    assert b'action="/login"' in login.data

    res = client.post("/login", data={"password": "s3cret"}, follow_redirects=False)
    assert res.status_code == 302
    assert res.headers["Location"] in {"/", "http://localhost/"}
    set_cookie = res.headers.get("Set-Cookie", "")
    assert "fc_session=" in set_cookie
    assert "Path=/" in set_cookie

    with patch("app.blueprints.health._db_status", return_value=("ok", True)):
        assert client.get("/health").status_code == 200
        assert client.get("/api/health").status_code == 200

    home = client.get("/")
    assert home.status_code == 200
    assert b"spa" in home.data


def test_money_prefix_login_cookie_api_and_health(app_factory, tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text(
        "<html><body>spa %%BASE_PATH%%</body></html>", encoding="utf-8"
    )
    (static / "assets").mkdir()
    (static / "assets" / "app.js").write_text("console.log('ok')", encoding="utf-8")
    app = app_factory(
        APP_PASSWORD="s3cret",
        BASE_PATH="/money",
        STATIC_FOLDER=str(static),
        PLAID_CLIENT_ID="id",
        PLAID_SECRET="sec",
    )
    client = app.test_client()

    root_login = client.get("/login", follow_redirects=False)
    assert root_login.status_code == 302
    assert "/money/login" in root_login.headers["Location"]
    login_page = client.get("/money/login")
    assert login_page.status_code == 200
    assert b'action="/money/login"' in login_page.data
    assert b'href="/"' in login_page.data
    assert b"nates-portfolio" not in login_page.data

    blocked = client.get("/money/")
    assert blocked.status_code == 302
    loc = blocked.headers["Location"]
    assert "/money/login" in loc
    assert "/money/money" not in loc

    res = client.post(
        "/money/login",
        data={"password": "s3cret", "next": "/money/"},
        follow_redirects=False,
    )
    assert res.status_code == 302
    assert res.headers["Location"] in {"/money/", "http://localhost/money/"}
    set_cookie = res.headers.get("Set-Cookie", "")
    assert "fc_session=" in set_cookie
    assert "Path=/money" in set_cookie

    with patch("app.blueprints.health._db_status", return_value=("ok", True)):
        assert client.get("/health").status_code == 200
        assert client.get("/money/health").status_code == 200
        assert client.get("/money/api/health").status_code == 200
        # Cookie Path=/money so the session is not sent to origin-root /api/*.
        assert client.get("/api/health").status_code == 401

    spa = client.get("/money/")
    assert spa.status_code == 200
    assert b"spa /money" in spa.data

    slashless = client.get("/money", follow_redirects=False)
    assert slashless.status_code == 308
    assert slashless.headers["Location"].endswith("/money/")

    asset = client.get("/money/assets/app.js")
    assert asset.status_code == 200
    assert b"console.log" in asset.data

    budget = client.get("/money/budget")
    assert budget.status_code == 200
    assert b"spa /money" in budget.data


def test_safe_next_stays_under_prefix(app_factory):
    app = app_factory(BASE_PATH="/money")
    with app.app_context():
        assert safe_next_url(None) == "/money/"
        assert safe_next_url("/money/budget") == "/money/budget"
        assert safe_next_url("/") == "/money/"
        assert safe_next_url("https://evil.example/") == "/money/"
        assert safe_next_url("//evil.example") == "/money/"
        assert join_base("/api/health") == "/money/api/health"


def test_forwarded_prefix_does_not_double_mount(app_factory):
    client = app_factory(APP_PASSWORD="s3cret", BASE_PATH="/money").test_client()
    res = client.get(
        "/money/login",
        headers={
            "X-Forwarded-Prefix": "/money",
            "X-Forwarded-Proto": "https",
            "X-Forwarded-Host": "projectserver.tail6f8e33.ts.net",
        },
    )
    assert res.status_code == 200
    assert b'action="/money/login"' in res.data
    assert b'action="/money/money/login"' not in res.data
    assert b"/money/money" not in res.data


def test_plaid_redirect_and_webhook_use_forwarded_host(app_factory, monkeypatch):
    app = app_factory(
        BASE_PATH="/money",
        PLAID_CLIENT_ID="id",
        PLAID_SECRET="sec",
        PLAID_REDIRECT_URI=None,
        PLAID_WEBHOOK_URL=None,
    )
    captured = {}

    class Fake:
        def link_token_create(self, req):
            captured["req"] = req.to_dict()
            return {"link_token": "link-prefixed"}

    monkeypatch.setattr("app.services.plaid_client.get_plaid_client", lambda: Fake())
    monkeypatch.setattr("app.blueprints.plaid_routes.current_user_id", lambda: 1)
    client = app.test_client()
    res = client.post(
        "/money/api/plaid/link-token",
        json={},
        headers={
            "X-Forwarded-Proto": "https",
            "X-Forwarded-Host": "projectserver.tail6f8e33.ts.net",
        },
    )
    assert res.status_code == 200, res.get_json()
    assert res.get_json()["link_token"] == "link-prefixed"
    assert (
        captured["req"]["redirect_uri"]
        == "https://projectserver.tail6f8e33.ts.net/money/"
    )
    assert (
        captured["req"]["webhook"]
        == "https://projectserver.tail6f8e33.ts.net/money/api/sync/webhook"
    )


def test_explicit_plaid_redirect_wins(app_factory, monkeypatch):
    app = app_factory(
        BASE_PATH="/money",
        PLAID_CLIENT_ID="id",
        PLAID_SECRET="sec",
        PLAID_REDIRECT_URI="https://example.test/custom-oauth",
        PLAID_WEBHOOK_URL="https://example.test/hooks/plaid",
    )
    captured = {}

    class Fake:
        def link_token_create(self, req):
            captured["req"] = req.to_dict()
            return {"link_token": "link-explicit"}

    monkeypatch.setattr("app.services.plaid_client.get_plaid_client", lambda: Fake())
    with app.test_request_context(
        "/money/api/plaid/link-token",
        headers={
            "X-Forwarded-Proto": "https",
            "X-Forwarded-Host": "projectserver.tail6f8e33.ts.net",
        },
    ):
        plaid_client.create_link_token("1")
    assert captured["req"]["redirect_uri"] == "https://example.test/custom-oauth"
    assert captured["req"]["webhook"] == "https://example.test/hooks/plaid"


def test_webhook_open_under_prefix_without_session(app_factory):
    client = app_factory(APP_PASSWORD="s3cret", BASE_PATH="/money").test_client()
    with patch("app.blueprints.sync_routes.db") as db:
        db.session.add = MagicMock()
        db.session.commit = MagicMock()
        res = client.post("/money/api/sync/webhook", json={"webhook_type": "ITEM"})
    # May 500 if models aren't created; auth must not 401.
    assert res.status_code != 401
