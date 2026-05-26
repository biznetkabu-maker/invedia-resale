"""SKU・商品名の正規化とブランドマッチ。"""
from __future__ import annotations

import re
from typing import Any

import pandas as pd

_NOISE_PATTERNS = (
    r"[🇯🇵【】［］（）()\[\]!！？?／/|｜・、。「」]",
    r"(在庫あり|日本直送|公式|限定|正規品|送料無料|即納|ポイント\d+倍)",
)


def clean_product_title(title: str) -> str:
    temp = str(title)
    for pattern in _NOISE_PATTERNS:
        temp = re.sub(pattern, " ", temp)
    return " ".join(temp.split())


def clean_search_query(title_jp: str) -> str:
    query = re.sub(r"【.*?】|［.*?］|\(.*?\)|\（.*?\）|\[.*?\]", " ", title_jp)
    for word in ("日本直送", "直送", "正規品", "公式", "送料無料"):
        query = query.replace(word, "")
    words = query.split()
    return " ".join(words[:8]) if words else ""


def extract_3letter_code(text: str) -> str:
    upper = text.upper()
    eng_words = re.findall(r"[A-Z]{2,}", upper)
    if eng_words:
        code = eng_words[0][:3]
    else:
        code = re.sub(r"[^A-Z0-9]", "", upper)[:3]
    return code.ljust(3, "X")[:3] if code else "GEN"


class BrandMatcher:
    """Master_Rules のブランドキーワードをインデックス化して高速照合。"""

    def __init__(self, rules_df: pd.DataFrame):
        self._rules: list[tuple[frozenset[str], dict[str, Any]]] = []
        for _, row in rules_df.iterrows():
            brand_str = str(row.get("Brand", "")).strip()
            if not brand_str:
                continue
            keywords = frozenset(
                k.strip().upper() for k in brand_str.split(",") if k.strip()
            )
            if keywords:
                self._rules.append((keywords, row.to_dict()))

    def match(self, clean_name: str) -> dict[str, Any] | None:
        upper = clean_name.upper()
        for keywords, rule in self._rules:
            if any(k in upper for k in keywords):
                return rule
        return None

    def add_rule(
        self,
        brand: str,
        item_code: str,
        target_code: str,
        *,
        category_id: str = "",
    ) -> None:
        keywords = frozenset({brand.strip().upper()}) if brand.strip() else frozenset()
        if not keywords:
            return
        self._rules.append(
            (
                keywords,
                {
                    "Brand": brand,
                    "Item_Code": item_code,
                    "Target_Code": target_code,
                    "Category_ID": category_id,
                },
            )
        )


def resolve_sku_codes(
    clean_name: str, matcher: BrandMatcher, jan: str
) -> tuple[str, str, str, dict[str, Any] | None]:
    """(sku, target_code, item_code, matched_rule) を返す。"""
    matched = matcher.match(clean_name)
    if matched is not None:
        b_code = str(matched.get("Item_Code", "")).strip()[:3].upper() or "GEN"
        t_code = str(matched.get("Target_Code", "")).strip()[:3].upper() or "NEW"
    else:
        b_code = extract_3letter_code(clean_name)
        t_code = "NEW"
    sku = f"{t_code}-{b_code}-{jan}"
    return sku, t_code, b_code, matched
