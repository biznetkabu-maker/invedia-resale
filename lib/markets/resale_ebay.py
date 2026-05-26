"""リセール向け eBay 出品（国内相場ベース）。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from config.settings import (
    EBAY_DEFAULT_IMAGE_URL,
    EBAY_DEFAULT_QUANTITY,
    EBAY_MARKETPLACE_CURRENCY,
)
from lib.ebay_category import resolve_ebay_category_id
from lib.resale.condition_mapping import ebay_inventory_condition
from lib.resale.channel_router import Channel
from lib.resale.pricing import jpy_to_usd
from lib.resale.templates import build_description, build_title


@dataclass(frozen=True)
class ResaleEbayDraft:
    sku: str
    title: str
    description: str
    category_id: str
    price_value: str
    currency: str
    quantity: int
    image_urls: list[str]
    weight_g: int
    condition: str


def row_to_draft(row: dict[str, Any]) -> ResaleEbayDraft:
    sku = str(row.get("SKU", "")).strip()
    title_jp = str(row.get("Title_JP", "")).strip()
    title_en = str(row.get("Title_EN", "")).strip()
    brand = str(row.get("Brand", "")).strip()
    condition = str(row.get("Condition", "A")).strip()
    search_query = title_jp

    if not sku:
        raise ValueError("SKU が空です")
    if not title_jp and not title_en:
        raise ValueError(f"タイトルが空です (SKU={sku})")

    image_urls: list[str] = []
    raw_images = str(row.get("Image_URLs", "")).strip()
    if raw_images:
        image_urls = [u.strip() for u in raw_images.split(",") if u.strip()]
    if not image_urls and EBAY_DEFAULT_IMAGE_URL:
        image_urls = [EBAY_DEFAULT_IMAGE_URL]
    if not image_urls:
        raise ValueError(
            "画像 URL がありません。EBAY_DEFAULT_IMAGE_URL または Image_URLs / data/resale_images を設定してください。"
        )

    price_usd = str(row.get("Price_USD", "")).strip()
    if not price_usd:
        price_jpy = row.get("Price_JPY", "0")
        try:
            price_usd = jpy_to_usd(int(float(str(price_jpy).replace(",", ""))))
        except ValueError as exc:
            raise ValueError(f"Price_JPY が数値ではありません: {price_jpy}") from exc

    title = str(row.get("Title_For_Listing", "")).strip() or build_title(
        title_jp, brand, Channel.EBAY, title_en=title_en
    )
    description = str(row.get("Description", "")).strip() or build_description(
        title_jp, brand, condition, Channel.EBAY, title_en=title_en
    )

    weight_raw = row.get("Weight_g", "300")
    try:
        weight_g = int(float(str(weight_raw).strip() or "300"))
    except ValueError:
        weight_g = 300

    return ResaleEbayDraft(
        sku=sku,
        title=title[:80],
        description=description,
        category_id=resolve_ebay_category_id(title_en or title_jp, title_jp, search_query),
        price_value=price_usd,
        currency=EBAY_MARKETPLACE_CURRENCY,
        quantity=EBAY_DEFAULT_QUANTITY,
        image_urls=image_urls[:12],
        weight_g=weight_g,
        condition=ebay_inventory_condition(condition),
    )
