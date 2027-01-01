from app.services.plaid_errors import (
    extract_error_code_from_text,
    item_needs_reconnect,
    parse_plaid_error,
)
from tests.conftest import make_api_exception

SCREENSHOT_DUMP = (
    "Status Code: 400 Reason: Bad Request HTTP response headers: HTTPHeaderDict("
    "{'Server': 'nginx', 'Date': 'Fri, 01 Jan 2027 19:42:50 GMT', "
    "'Content-Type': 'application/json', 'Content-Length': '469', "
    "'Connection': 'keep-alive', 'plaid-version': '2020-09-14'}) "
    "HTTP response body: { \"display_message\": null, "
    "\"documentation_url\": \"https://plaid.com/docs/errors/item/#item_login_required\", "
    "\"error_code\": \"ITEM_LOGIN_REQUIRED\", "
    "\"error_message\": \"the login details of this item have changed "
    "(credentials, MFA, or required user action) and a user login is required "
    "to update this information. use Link's update mode to restore the item to a good state\", "
    "\"error_type\": \"ITEM_ERROR\", \"request_id\": \"5bacfd5e3b83237\", "
    "\"suggested_action\": null }"
)


def test_parse_api_exception_item_login_required():
    exc = make_api_exception(
        "ITEM_LOGIN_REQUIRED",
        "the login details of this item have changed",
    )
    parsed = parse_plaid_error(exc)
    assert parsed["error_code"] == "ITEM_LOGIN_REQUIRED"
    assert "Reconnect" in parsed["user_message"]
    assert "HTTPHeaderDict" not in parsed["user_message"]
    assert "Status Code" not in parsed["user_message"]


def test_parse_screenshot_http_dump():
    parsed = parse_plaid_error(SCREENSHOT_DUMP)
    assert parsed["error_code"] == "ITEM_LOGIN_REQUIRED"
    assert "sign in again" in parsed["user_message"].lower()
    assert "HTTPHeaderDict" not in parsed["user_message"]


def test_extract_error_code_from_text():
    assert extract_error_code_from_text(SCREENSHOT_DUMP) == "ITEM_LOGIN_REQUIRED"
    assert extract_error_code_from_text("plain failure") is None


def test_item_needs_reconnect_from_legacy_error_blob():
    class Fake:
        status = "sync_error"
        error_code = None
        error = SCREENSHOT_DUMP

    assert item_needs_reconnect(Fake()) is True


def test_disconnected_items_do_not_need_reconnect():
    class Fake:
        status = "disconnected"
        error_code = "ITEM_LOGIN_REQUIRED"
        error = "x"

    assert item_needs_reconnect(Fake()) is False
