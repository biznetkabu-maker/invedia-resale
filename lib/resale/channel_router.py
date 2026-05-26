"""チャネル自動選択ロジック（Step 1）。"""
from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from typing import Any

from config.settings import RESALE_RULES_PATH
from lib.resale.classifier import ProductClass


class Channel(str, Enum):
    EBAY = "ebay"
    MERCARI = "mercari"
    RAKUMA = "rakuma"


@dataclass(frozen=True)
class ChannelAssignment:
    channel: Channel
    reason: str
    is_mirror: bool = False


@lru_cache(maxsize=1)
def _load_rules() -> dict[str, Any]:
    if not RESALE_RULES_PATH.exists():
        return {}
    data = json.loads(RESALE_RULES_PATH.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _normalize_condition(condition: str) -> str:
    c = str(condition).strip().upper().replace("Ａ", "A").replace("Ｂ", "B").replace("Ｃ", "C")
    if c in ("A", "A-", "B", "C"):
        return c
    if c.startswith("A"):
        return "A-"
    return c


def select_channel(
    product_class: ProductClass,
    condition: str,
    *,
    current_channel: Channel | None = None,
    is_circulation: bool = False,
) -> ChannelAssignment:
    """分類・状態から出品チャネルを自動決定。"""
    rules = _load_rules().get("channel_rules", {})
    cond = _normalize_condition(condition)
    cls = product_class.value

    if is_circulation and current_channel == Channel.EBAY:
        return ChannelAssignment(
            channel=Channel.MERCARI,
            reason="eBay 30日未売 → メルカリへ移動",
        )

    if is_circulation and current_channel == Channel.MERCARI:
        return ChannelAssignment(
            channel=Channel.RAKUMA,
            reason="メルカリ 30日未売 → ラクマへミラー",
            is_mirror=True,
        )

    ebay_rules = rules.get("ebay", {})
    ebay_cats = set(ebay_rules.get("categories", []))
    ebay_conds = set(ebay_rules.get("conditions", ["A", "A-"]))

    if cls in ebay_cats and cond in ebay_conds:
        return ChannelAssignment(
            channel=Channel.EBAY,
            reason=f"{cls} + 状態{cond} → eBay（高単価・海外）",
        )

    mercari_rules = rules.get("mercari", {})
    mercari_cats = set(mercari_rules.get("categories", [])) | set(
        mercari_rules.get("also_categories", [])
    )
    mercari_conds = set(mercari_rules.get("conditions", ["B", "C"])) | set(
        mercari_rules.get("also_conditions", [])
    )

    # ラクマは初回出品先にならない（メルカリ出品後にミラー）
    if cls in mercari_cats or cond in mercari_conds or cls == ProductClass.UNKNOWN.value:
        return ChannelAssignment(
            channel=Channel.MERCARI,
            reason=f"{cls} + 状態{cond} → メルカリ（国内回転）",
        )

    if cls in ebay_cats:
        return ChannelAssignment(
            channel=Channel.EBAY,
            reason=f"{cls} → eBay（ブランド優先）",
        )

    return ChannelAssignment(
        channel=Channel.MERCARI,
        reason=f"{cls} → メルカリ（デフォルト回転）",
    )


def mirror_channel(source: Channel) -> Channel | None:
    """メルカリ出品後のミラー先チャネル。"""
    rules = _load_rules().get("channel_rules", {})
    rakuma = rules.get("rakuma", {})
    if source == Channel.MERCARI and rakuma.get("mirror_from") == "mercari":
        return Channel.RAKUMA
    return None


def days_before_move(channel: Channel) -> int:
    rules = _load_rules().get("channel_rules", {})
    if channel == Channel.EBAY:
        return int(rules.get("ebay", {}).get("days_before_move", 30))
    if channel == Channel.MERCARI:
        return int(rules.get("mercari", {}).get("days_before_move", 30))
    return int(rules.get("rakuma", {}).get("days_before_action", 60))


def clear_router_cache() -> None:
    _load_rules.cache_clear()
