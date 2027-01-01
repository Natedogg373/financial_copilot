"""Password gate behavior for optional APP_PASSWORD self-hosting."""

from unittest.mock import patch

from app.auth_gate import password_matches


def test_password_matches_constant_time_equality():
    assert password_matches("correct-horse", "correct-horse") is True
    assert password_matches("wrong", "correct-horse") is False
    assert password_matches("", "x") is False


def test_gate_unset_keeps_api_open(app_factory):
    client = app_factory(APP_PASSWORD="").test_client()
    with patch("app.blueprints.health._db_status", return_value=("ok", True)):
        res = client.get("/api/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"


def test_gate_set_blocks_api_with_401(app_factory):
    client = app_factory(APP_PASSWORD="s3cret").test_client()
    res = client.get("/api/health")
    assert res.status_code == 401
    assert res.get_json()["error"] == "unauthorized"


def test_gate_set_redirects_pages_to_login(app_factory, tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<html><body>spa</body></html>", encoding="utf-8")
    client = app_factory(APP_PASSWORD="s3cret", STATIC_FOLDER=str(static)).test_client()

    res = client.get("/", follow_redirects=False)
    assert res.status_code == 302
    assert "/login" in res.headers["Location"]


def test_health_always_open_when_gate_set(app_factory):
    client = app_factory(APP_PASSWORD="s3cret").test_client()
    with patch("app.blueprints.health._db_status", return_value=("ok", True)):
        res = client.get("/health")
    assert res.status_code == 200
    body = res.get_json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"


def test_login_page_renders_when_gate_set(app_factory):
    client = app_factory(APP_PASSWORD="s3cret").test_client()
    res = client.get("/login")
    assert res.status_code == 200
    assert b"Financial Copilot" in res.data
    assert b'type="password"' in res.data
    assert b'class="portfolio-link"' in res.data
    assert b'href="/"' in res.data
    assert b"nates-portfolio" not in res.data
    assert b"&larr; Portfolio" in res.data or "← Portfolio".encode("utf-8") in res.data
    assert b'target="_blank"' not in res.data


def test_correct_password_grants_access(app_factory, tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<html><body>spa-home</body></html>", encoding="utf-8")
    client = app_factory(APP_PASSWORD="s3cret", STATIC_FOLDER=str(static)).test_client()

    blocked = client.get("/api/accounts")
    assert blocked.status_code == 401

    login = client.post("/login", data={"password": "s3cret"}, follow_redirects=False)
    assert login.status_code == 302

    with patch("app.blueprints.health._db_status", return_value=("ok", True)):
        api = client.get("/api/health")
    assert api.status_code == 200

    home = client.get("/")
    assert home.status_code == 200
    assert b"spa-home" in home.data


def test_wrong_password_stays_locked(app_factory):
    client = app_factory(APP_PASSWORD="s3cret").test_client()
    res = client.post("/login", data={"password": "nope"})
    assert res.status_code == 401
    assert b"Incorrect password" in res.data
    api = client.get("/api/accounts")
    assert api.status_code == 401


def test_logout_revokes_session(app_factory):
    client = app_factory(APP_PASSWORD="s3cret").test_client()
    client.post("/login", data={"password": "s3cret"})
    with patch("app.blueprints.health._db_status", return_value=("ok", True)):
        assert client.get("/api/health").status_code == 200
    out = client.get("/logout", follow_redirects=False)
    assert out.status_code == 302
    assert client.get("/api/health").status_code == 401


def test_secure_cookie_when_forwarded_proto_https(app_factory):
    client = app_factory(APP_PASSWORD="s3cret").test_client()
    res = client.post(
        "/login",
        data={"password": "s3cret"},
        headers={"X-Forwarded-Proto": "https"},
        follow_redirects=False,
    )
    assert res.status_code == 302
    set_cookie = res.headers.get("Set-Cookie", "")
    assert "fc_session=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "SameSite=Lax" in set_cookie
    assert "Secure" in set_cookie


def test_health_reports_db_error_without_auth(app_factory):
    client = app_factory(APP_PASSWORD="s3cret").test_client()
    with patch("app.blueprints.health._db_status", return_value=("error", False)):
        res = client.get("/health")
    assert res.status_code == 200
    body = res.get_json()
    assert body["status"] == "degraded"
    assert body["database"] == "error"
