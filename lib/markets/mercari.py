"""メルカリ向け出品エクスポート。"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lib.resale.image_urls import parse_image_urls
from lib.resale.condition_mapping import mercari_condition_label
from lib.resale.templates import build_description, build_title
from lib.resale.channel_router import Channel


MERCARI_CSV_HEADER = [
    "SKU",
    "商品名",
    "商品説明",
    "販売価格",
    "カテゴリ",
    "商品の状態",
    "配送料の負担",
    "発送元の地域",
    "発送までの日数",
    "画像URL",
]


@dataclass(frozen=True)
class MercariListingDraft:
    sku: str
    title: str
    description: str
    price_jpy: int
    condition: str
    category: str
    image_urls: tuple[str, ...] = ()


def _condition_label(condition: str) -> str:
    return mercari_condition_label(condition)


def row_to_draft(row: dict[str, Any]) -> MercariListingDraft:
    sku = str(row.get("SKU", "")).strip()
    title_jp = str(row.get("Title_JP", "")).strip()
    brand = str(row.get("Brand", "")).strip()
    condition = str(row.get("Condition", "B")).strip()

    price_raw = row.get("Mercari_Price_JPY") or row.get("Price_JPY", "0")
    try:
        price_jpy = int(float(str(price_raw).replace(",", "")))
    except ValueError as exc:
        raise ValueError(f"Price_JPY が数値ではありません: {price_raw}") from exc

    if not sku:
        raise ValueError("SKU が空です")
    if not title_jp:
        raise ValueError(f"Title_JP が空です (SKU={sku})")
    if price_jpy <= 0:
        raise ValueError(f"価格が不正です (SKU={sku}, price={price_jpy})")

    title = str(row.get("Title_For_Listing", "")).strip() or build_title(title_jp, brand, Channel.MERCARI)
    description = str(row.get("Description", "")).strip() or build_description(
        title_jp, brand, condition, Channel.MERCARI
    )

    return MercariListingDraft(
        sku=sku,
        title=title[:40],
        description=description,
        price_jpy=price_jpy,
        condition=condition,
        category=str(row.get("Classification", "")),
        image_urls=parse_image_urls(row.get("Image_URLs", "")),
    )


def draft_to_csv_row(draft: MercariListingDraft, *, image_url: str = "") -> dict[str, str]:
    img = image_url or (draft.image_urls[0] if draft.image_urls else "")
    return {
        "SKU": draft.sku,
        "商品名": draft.title,
        "商品説明": draft.description,
        "販売価格": str(draft.price_jpy),
        "カテゴリ": draft.category,
        "商品の状態": _condition_label(draft.condition),
        "配送料の負担": "送料込み(出品者負担)",
        "発送元の地域": "東京都",
        "発送までの日数": "1〜2日で発送",
        "画像URL": img,
    }


def export_csv(drafts: list[MercariListingDraft], output_path: Path, *, image_url: str = "") -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=MERCARI_CSV_HEADER)
        writer.writeheader()
        for draft in drafts:
            row_url = image_url or (draft.image_urls[0] if draft.image_urls else "")
            writer.writerow(draft_to_csv_row(draft, image_url=row_url))
    return output_path
