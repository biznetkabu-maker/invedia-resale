"""内部状態コード → 各 PF 向け condition ラベル。"""
from __future__ import annotations

EBAY_CONDITION_MAP = {
    "A": "USED_EXCELLENT",
    "A-": "USED_VERY_GOOD",
    "B": "USED_GOOD",
    "C": "USED_ACCEPTABLE",
}

MERCARI_CONDITION_MAP = {
    "A": "未使用に近い",
    "A-": "未使用に近い",
    "B": "目立った傷や汚れなし",
    "C": "やや傷や汚れあり",
}

RAKUMA_CONDITION_MAP = {
    "A": "未使用に近い",
    "A-": "未使用に近い",
    "B": "目立った傷や汚れなし",
    "C": "やや傷や汚れあり",
}


def _normalize(condition: str) -> str:
    c = str(condition).strip().upper().replace("Ａ", "A").replace("Ｂ", "B").replace("Ｃ", "C")
    if c in ("A", "A-", "B", "C"):
        return c
    if c.startswith("A"):
        return "A-"
    return c if c in EBAY_CONDITION_MAP else "B"


def ebay_inventory_condition(condition: str) -> str:
    return EBAY_CONDITION_MAP.get(_normalize(condition), "USED_GOOD")


def mercari_condition_label(condition: str) -> str:
    return MERCARI_CONDITION_MAP.get(_normalize(condition), "目立った傷や汚れなし")


def rakuma_condition_label(condition: str) -> str:
    return RAKUMA_CONDITION_MAP.get(_normalize(condition), "目立った傷や汚れなし")
