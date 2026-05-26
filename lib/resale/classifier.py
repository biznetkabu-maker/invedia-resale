"""仕入れ後の自動分類（Step 0）。"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from typing import Any

from config.settings import RESALE_RULES_PATH


class ProductClass(str, Enum):
    HIGH_BRAND = "high_brand"
    VINTAGE = "vintage"
    MIDDLE_BRAND = "middle_brand"
    ACCESSORY_925 = "accessory_925"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ClassificationResult:
    product_class: ProductClass
    brand: str
    confidence: str
    matched_keywords: tuple[str, ...]


@lru_cache(maxsize=1)
def _load_rules() -> dict[str, Any]:
    if not RESALE_RULES_PATH.exists():
        return {}
    data = json.loads(RESALE_RULES_PATH.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", str(text).upper().strip())


def _find_brand(text: str, brands: list[str]) -> str | None:
    upper = _normalize(text)
    for brand in brands:
        if brand.upper() in upper:
            return brand
    return None


def _keyword_matches(upper: str, keyword: str) -> bool:
    """数字に埋もれた誤検知を避ける（例: 20000円 → 2000）。"""
    kw = keyword.upper()
    start = 0
    while start < len(upper):
        pos = upper.find(kw, start)
        if pos == -1:
            return False
        before = upper[pos - 1] if pos > 0 else " "
        after_pos = pos + len(kw)
        after = upper[after_pos] if after_pos < len(upper) else " "
        if not (before.isdigit() or after.isdigit()):
            return True
        start = pos + 1
    return False


def _has_vintage_signal(text: str, keywords: list[str]) -> bool:
    upper = _normalize(text)
    return any(_keyword_matches(upper, kw) for kw in keywords)


def classify_product(
    title: str,
    *,
    brand_hint: str = "",
    year_hint: str = "",
) -> ClassificationResult:
    """商品タイトルから4分類へ自動振り分け。"""
    rules = _load_rules().get("classification", {})
    high_brands = rules.get("high_brand", [])
    middle_brands = rules.get("middle_brand", [])
    accessory_brands = rules.get("accessory_925", [])
    vintage_keywords = rules.get("vintage_keywords", [])

    combined = f"{title} {brand_hint} {year_hint}"
    matched: list[str] = []

    brand = brand_hint.strip()
    if not brand:
        for candidates in (high_brands, middle_brands, accessory_brands):
            found = _find_brand(combined, candidates)
            if found:
                brand = found
                matched.append(found)
                break

    if _has_vintage_signal(combined, vintage_keywords):
        matched.extend(kw for kw in vintage_keywords if kw.upper() in _normalize(combined))
        return ClassificationResult(
            product_class=ProductClass.VINTAGE,
            brand=brand,
            confidence="high" if matched else "medium",
            matched_keywords=tuple(dict.fromkeys(matched)),
        )

    if _find_brand(combined, high_brands):
        b = _find_brand(combined, high_brands) or brand
        return ClassificationResult(
            product_class=ProductClass.HIGH_BRAND,
            brand=b,
            confidence="high",
            matched_keywords=(b,),
        )

    if _find_brand(combined, accessory_brands):
        b = _find_brand(combined, accessory_brands) or brand
        return ClassificationResult(
            product_class=ProductClass.ACCESSORY_925,
            brand=b,
            confidence="high",
            matched_keywords=(b,),
        )

    if _find_brand(combined, middle_brands):
        b = _find_brand(combined, middle_brands) or brand
        return ClassificationResult(
            product_class=ProductClass.MIDDLE_BRAND,
            brand=b,
            confidence="high",
            matched_keywords=(b,),
        )

    return ClassificationResult(
        product_class=ProductClass.UNKNOWN,
        brand=brand,
        confidence="low",
        matched_keywords=tuple(matched),
    )


def clear_classifier_cache() -> None:
    _load_rules.cache_clear()
