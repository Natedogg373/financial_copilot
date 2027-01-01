"""Plaid API client wrapper."""

from __future__ import annotations

from flask import current_app

from app.base_path import plaid_redirect_uri, plaid_webhook_url
from plaid import ApiClient, Configuration
from plaid.api import plaid_api
from plaid.model.country_code import CountryCode
from plaid.model.investments_holdings_get_request import InvestmentsHoldingsGetRequest
from plaid.model.item_public_token_exchange_request import ItemPublicTokenExchangeRequest
from plaid.model.link_token_create_request import LinkTokenCreateRequest
from plaid.model.link_token_create_request_update import LinkTokenCreateRequestUpdate
from plaid.model.link_token_create_request_user import LinkTokenCreateRequestUser
from plaid.model.link_token_transactions import LinkTokenTransactions
from plaid.model.products import Products
from plaid.model.accounts_get_request import AccountsGetRequest
from plaid.model.item_remove_request import ItemRemoveRequest
from plaid.model.transactions_sync_request import TransactionsSyncRequest


_ENV_HOST = {
    "sandbox": "https://sandbox.plaid.com",
    "development": "https://development.plaid.com",
    "production": "https://production.plaid.com",
}


def get_plaid_client() -> plaid_api.PlaidApi:
    env = (current_app.config.get("PLAID_ENV") or "sandbox").lower()
    host = _ENV_HOST.get(env, _ENV_HOST["sandbox"])
    configuration = Configuration(
        host=host,
        api_key={
            "clientId": current_app.config["PLAID_CLIENT_ID"],
            "secret": current_app.config["PLAID_SECRET"],
        },
    )
    return plaid_api.PlaidApi(ApiClient(configuration))


def _products() -> list[Products]:
    out = []
    for name in current_app.config["PLAID_PRODUCTS"]:
        try:
            out.append(Products(name))
        except ValueError:
            continue
    return out or [Products("transactions")]


def _optional_products() -> list[Products]:
    out = []
    for name in current_app.config.get("PLAID_OPTIONAL_PRODUCTS") or []:
        try:
            out.append(Products(name))
        except ValueError:
            continue
    return out


def _countries() -> list[CountryCode]:
    out = []
    for code in current_app.config["PLAID_COUNTRY_CODES"]:
        try:
            out.append(CountryCode(code))
        except ValueError:
            continue
    return out or [CountryCode("US")]


def create_link_token(
    client_user_id: str,
    *,
    access_token: str | None = None,
    account_selection: bool = False,
) -> str:
    """Create a Link token.

    When ``access_token`` is set this is Plaid Link **update mode** for that Item.
    Do not pass products (or days_requested) in update mode.
    """
    client = get_plaid_client()
    kwargs: dict = {
        "client_name": "Financial Copilot",
        "country_codes": _countries(),
        "language": "en",
        "user": LinkTokenCreateRequestUser(client_user_id=client_user_id),
    }
    redirect = plaid_redirect_uri()
    if redirect:
        kwargs["redirect_uri"] = redirect
    webhook = plaid_webhook_url()
    if webhook:
        kwargs["webhook"] = webhook

    if access_token:
        kwargs["access_token"] = access_token
        if account_selection:
            kwargs["update"] = LinkTokenCreateRequestUpdate(account_selection_enabled=True)
    else:
        # Default Plaid history is 90 days; request up to 24 months for forecasting.
        days_requested = int(current_app.config.get("PLAID_TRANSACTIONS_DAYS_REQUESTED") or 730)
        days_requested = max(30, min(days_requested, 730))
        kwargs["products"] = _products()
        kwargs["transactions"] = LinkTokenTransactions(days_requested=days_requested)
        optional = _optional_products()
        if optional:
            # Don't block institutions that lack investments (etc.)
            kwargs["required_if_supported_products"] = optional

    req = LinkTokenCreateRequest(**kwargs)
    resp = client.link_token_create(req)
    return resp["link_token"]


def exchange_public_token(public_token: str) -> dict:
    client = get_plaid_client()
    req = ItemPublicTokenExchangeRequest(public_token=public_token)
    resp = client.item_public_token_exchange(req)
    return {
        "access_token": resp["access_token"],
        "item_id": resp["item_id"],
    }


def get_accounts(access_token: str) -> dict:
    client = get_plaid_client()
    resp = client.accounts_get(AccountsGetRequest(access_token=access_token))
    return resp.to_dict()


def sync_transactions(access_token: str, cursor: str | None = None) -> dict:
    client = get_plaid_client()
    kwargs: dict = {"access_token": access_token}
    if cursor:
        kwargs["cursor"] = cursor
    resp = client.transactions_sync(TransactionsSyncRequest(**kwargs))
    return resp.to_dict()


def get_investment_holdings(access_token: str) -> dict:
    client = get_plaid_client()
    resp = client.investments_holdings_get(
        InvestmentsHoldingsGetRequest(access_token=access_token)
    )
    return resp.to_dict()


def remove_item(access_token: str) -> dict:
    """Invalidate the Item at Plaid so it no longer counts against connection limits."""
    client = get_plaid_client()
    resp = client.item_remove(ItemRemoveRequest(access_token=access_token))
    return resp.to_dict()
