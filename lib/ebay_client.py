"""eBay Sell Inventory / Account API クライアント。"""
from __future__ import annotations

import logging
from typing import Any
from urllib.parse import quote

import requests

from config.settings import (
    EBAY_FULFILLMENT_POLICY_ID,
    EBAY_LOCATION_CITY,
    EBAY_LOCATION_COUNTRY,
    EBAY_MARKETPLACE_ID,
    EBAY_MERCHANT_LOCATION_KEY,
    EBAY_PAYMENT_POLICY_ID,
    EBAY_RETURN_POLICY_ID,
    EBAY_SANDBOX,
)
from lib.ebay_auth import get_user_access_token

logger = logging.getLogger("invedia")


def _api_base() -> str:
    return "https://api.sandbox.ebay.com" if EBAY_SANDBOX else "https://api.ebay.com"


def _encode_sku(sku: str) -> str:
    return quote(sku, safe="")


class EbayClient:
    def __init__(self, access_token: str | None = None):
        self.access_token = access_token or get_user_access_token()
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            }
        )

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        ok_statuses: tuple[int, ...] = (200, 201, 204),
    ) -> dict[str, Any] | None:
        url = f"{_api_base()}{path}"
        resp = self.session.request(
            method,
            url,
            params=params,
            json=json_body,
            timeout=60,
        )
        if resp.status_code not in ok_statuses:
            raise RuntimeError(f"eBay API {method} {path} ({resp.status_code}): {resp.text}")
        if not resp.text.strip():
            return None
        return resp.json()

    def ensure_location(self) -> None:
        key = EBAY_MERCHANT_LOCATION_KEY
        body = {
            "location": {
                "address": {
                    "city": EBAY_LOCATION_CITY,
                    "country": EBAY_LOCATION_COUNTRY,
                }
            },
            "locationTypes": ["WAREHOUSE"],
            "name": "Invedia Default Location",
            "merchantLocationStatus": "ENABLED",
        }
        try:
            self._request("POST", f"/sell/inventory/v1/location/{key}", json_body=body)
        except RuntimeError as exc:
            message = str(exc)
            if "25002" in message or "already exists" in message.lower():
                logger.info("eBay location %s は既に存在します", key)
                return
            raise

    def upsert_inventory_item(
        self,
        *,
        sku: str,
        title: str,
        description: str,
        image_urls: list[str],
        quantity: int,
        condition: str = "USED_GOOD",
    ) -> None:
        body = {
            "availability": {
                "shipToLocationAvailability": {"quantity": quantity},
            },
            "condition": condition,
            "product": {
                "title": title[:80],
                "description": description[:4000],
                "imageUrls": image_urls[:12],
            },
        }
        self._request(
            "PUT",
            f"/sell/inventory/v1/inventory_item/{_encode_sku(sku)}",
            json_body=body,
            ok_statuses=(200, 201, 204),
        )

    def get_offers_for_sku(self, sku: str) -> list[dict[str, Any]]:
        data = self._request(
            "GET",
            "/sell/inventory/v1/offer",
            params={"sku": sku, "marketplace_id": EBAY_MARKETPLACE_ID},
        )
        if not data:
            return []
        return list(data.get("offers", []))

    def create_offer(
        self,
        *,
        sku: str,
        category_id: str,
        price_value: str,
        currency: str,
        description: str,
        quantity: int,
    ) -> str:
        body = {
            "sku": sku,
            "marketplaceId": EBAY_MARKETPLACE_ID,
            "format": "FIXED_PRICE",
            "availableQuantity": quantity,
            "categoryId": category_id,
            "listingDescription": description[:4000],
            "merchantLocationKey": EBAY_MERCHANT_LOCATION_KEY,
            "pricingSummary": {
                "price": {"value": price_value, "currency": currency},
            },
            "listingPolicies": {
                "paymentPolicyId": EBAY_PAYMENT_POLICY_ID,
                "returnPolicyId": EBAY_RETURN_POLICY_ID,
                "fulfillmentPolicyId": EBAY_FULFILLMENT_POLICY_ID,
            },
        }
        data = self._request("POST", "/sell/inventory/v1/offer", json_body=body, ok_statuses=(201,))
        offer_id = str((data or {}).get("offerId", "")).strip()
        if not offer_id:
            raise RuntimeError(f"offerId が返りませんでした: {data}")
        return offer_id

    def publish_offer(self, offer_id: str) -> dict[str, Any]:
        data = self._request(
            "POST",
            f"/sell/inventory/v1/offer/{offer_id}/publish",
            ok_statuses=(200,),
        )
        return data or {}

    def withdraw_offer(self, offer_id: str) -> None:
        self._request(
            "POST",
            f"/sell/inventory/v1/offer/{offer_id}/withdraw",
            ok_statuses=(200, 204),
        )

    def withdraw_sku(self, sku: str) -> bool:
        offers = self.get_offers_for_sku(sku)
        withdrawn = False
        for offer in offers:
            offer_id = str(offer.get("offerId", "")).strip()
            status = str(offer.get("status", "")).upper()
            if offer_id and status in ("PUBLISHED", "ACTIVE", ""):
                try:
                    self.withdraw_offer(offer_id)
                    withdrawn = True
                    logger.info("eBay withdraw sku=%s offer=%s", sku, offer_id)
                except RuntimeError as exc:
                    logger.warning("eBay withdraw failed sku=%s: %s", sku, exc)
        return withdrawn

    def get_recent_orders(self, *, limit: int = 50) -> list[dict[str, Any]]:
        data = self._request(
            "GET",
            "/sell/fulfillment/v1/order",
            params={"limit": limit},
        )
        return list((data or {}).get("orders", []))

    def list_fulfillment_policies(self) -> list[dict[str, Any]]:
        data = self._request(
            "GET",
            "/sell/account/v1/fulfillment_policy",
            params={"marketplace_id": EBAY_MARKETPLACE_ID},
        )
        return list((data or {}).get("fulfillmentPolicies", []))

    def list_payment_policies(self) -> list[dict[str, Any]]:
        data = self._request(
            "GET",
            "/sell/account/v1/payment_policy",
            params={"marketplace_id": EBAY_MARKETPLACE_ID},
        )
        return list((data or {}).get("paymentPolicies", []))

    def list_return_policies(self) -> list[dict[str, Any]]:
        data = self._request(
            "GET",
            "/sell/account/v1/return_policy",
            params={"marketplace_id": EBAY_MARKETPLACE_ID},
        )
        return list((data or {}).get("returnPolicies", []))


def validate_listing_policies() -> None:
    missing = [
        name
        for name, value in (
            ("EBAY_PAYMENT_POLICY_ID", EBAY_PAYMENT_POLICY_ID),
            ("EBAY_RETURN_POLICY_ID", EBAY_RETURN_POLICY_ID),
            ("EBAY_FULFILLMENT_POLICY_ID", EBAY_FULFILLMENT_POLICY_ID),
        )
        if not value
    ]
    if missing:
        raise RuntimeError(
            "eBay Business Policy ID が未設定です。.env に "
            + ", ".join(missing)
            + " を設定するか、scripts/ebay_list_policies.py で確認してください。"
        )
