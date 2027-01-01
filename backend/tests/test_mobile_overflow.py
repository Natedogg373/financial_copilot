"""No horizontal page overflow under BASE_PATH=/money at phone and desktop widths."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")

from tests.layout_harness import LAYOUT_PASSWORD, DIST, create_layout_app

WIDTHS = (320, 375, 390, 430, 1280)
# Login plus every in-app tab. Home also covers net-worth overview, bars, holdings,
# illiquid, and Plaid/accounts after expanding those panels.
PATHS = (
    ("login", "/money/login", False),
    ("home", "/money/", True),
    ("budget", "/money/budget", True),
    ("future", "/money/future", True),
    ("taxes", "/money/taxes", True),
    ("subscriptions", "/money/subscriptions", True),
    ("cards", "/money/cards", True),
)


@pytest.fixture(scope="module")
def layout_origin():
    if not (DIST / "index.html").is_file():
        pytest.skip("frontend/dist missing — run npm run build in frontend/")
    app = create_layout_app()
    from werkzeug.serving import make_server

    server = make_server("127.0.0.1", 0, app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_port}"
    for _ in range(40):
        try:
            import urllib.request

            urllib.request.urlopen(f"{origin}/health", timeout=0.4)
            break
        except Exception:
            time.sleep(0.1)
    else:
        server.shutdown()
        pytest.fail("layout server did not start")
    yield origin
    server.shutdown()


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        yield browser
        browser.close()


def _overflow(page):
    return page.evaluate(
        """() => ({
          scrollWidth: document.documentElement.scrollWidth,
          innerWidth: window.innerWidth,
          viewport: document.querySelector('meta[name="viewport"]')?.content || '',
        })"""
    )


def _login(page, origin):
    page.goto(f"{origin}/money/login", wait_until="networkidle")
    page.fill("input[type=password]", LAYOUT_PASSWORD)
    page.click("button[type=submit]")
    page.wait_for_url("**/money/**")
    page.wait_for_timeout(400)


def _prepare_tab(page, name, width):
    if name == "home":
        for btn in page.locator("button", has_text="Show holdings").all():
            if btn.is_visible():
                btn.click()
        illiquid = page.locator("button.illiquid-toggle")
        if illiquid.count() and illiquid.first.is_visible():
            illiquid.first.click()
        page.wait_for_timeout(200)
    elif name == "future":
        nw = page.get_by_role("button", name="Net worth", exact=True)
        if nw.count():
            nw.first.click()
            page.wait_for_timeout(400)
    elif name == "taxes":
        iso = page.get_by_role("button", name="ISO exercises · AMT")
        if iso.count() and iso.first.is_visible():
            iso.first.click()
        archive = page.get_by_role("button", name="Archive")
        if archive.count() and archive.first.is_visible():
            archive.first.click()
        page.wait_for_timeout(200)


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("name,path,authed", PATHS)
def test_no_horizontal_overflow(layout_origin, browser, width, name, path, authed):
    context = browser.new_context(viewport={"width": width, "height": 900})
    page = context.new_page()
    try:
        if authed:
            _login(page, layout_origin)
        page.goto(f"{layout_origin}{path}", wait_until="networkidle")
        page.set_viewport_size({"width": width, "height": 900})
        page.wait_for_timeout(350)
        _prepare_tab(page, name, width)
        metrics = _overflow(page)
        assert "width=device-width" in metrics["viewport"], metrics
        assert metrics["scrollWidth"] <= metrics["innerWidth"] + 1, (
            f"{name} @{width}px overflow: scrollWidth={metrics['scrollWidth']} "
            f"innerWidth={metrics['innerWidth']}"
        )
    finally:
        context.close()
