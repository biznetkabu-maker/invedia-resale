"""在庫の自動循環（Step 4: 30日ルール）— 赤字値下げを防止。"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from functools import lru_cache
from typing import Any

from config.settings import RESALE_RULES_PATH
from lib.resale.channel_router import Channel, days_before_move, select_channel
from lib.resale.classifier import ProductClass
from lib.resale.economics import adjust_market_for_condition, analyze_listing, min_viable_list_price
from lib.resale.pricing import calculate_channel_prices


class CirculationAction(str, Enum):
    MOVE_CHANNEL = "move_channel"
    DISCOUNT = "discount"
    BUNDLE = "bundle"
    FINAL_MARKDOWN = "final_markdown"
    LIQUIDATE = "liquidate"
    NO_ACTION = "no_action"


@dataclass(frozen=True)
class CirculationPlan:
    sku: str
    action: CirculationAction
    from_channel: Channel
    to_channel: Channel | None
    days_listed: int
    new_price_jpy: int
    reason: str


@lru_cache(maxsize=1)
def _load_rules() -> dict[str, Any]:
    if not RESALE_RULES_PATH.exists():
        return {}
    data = json.loads(RESALE_RULES_PATH.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _parse_date(value: Any) -> date | None:
    if not value or str(value).strip() in ("", "nan", "None"):
        return None
    raw = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(raw[:19], fmt).date()
        except ValueError:
            continue
    return None


def _parse_channel(value: Any) -> Channel | None:
    raw = str(value).strip().lower()
    for ch in Channel:
        if ch.value == raw:
            return ch
    return None


def _parse_product_class(value: Any) -> ProductClass:
    raw = str(value).strip().lower()
    for cls in ProductClass:
        if cls.value == raw:
            return cls
    return ProductClass.UNKNOWN


def _parse_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(str(value).replace(",", "").strip() or default)
    except ValueError:
        return default


def _safe_price(
    strategy_price: int,
    cost_jpy: float,
    channel: Channel,
    *,
    weight_g: float,
    allow_below_cost: bool = False,
) -> int | None:
    """循環後価格が利益確保ライン以上か確認。"""
    floor = min_viable_list_price(cost_jpy, channel, weight_g=weight_g)
    if strategy_price >= floor:
        return strategy_price
    if allow_below_cost:
        return max(floor, 500)
    analysis = analyze_listing(cost_jpy, strategy_price, channel, weight_g=weight_g)
    if analysis.profit_jpy >= 0:
        return strategy_price
    return None


def evaluate_circulation(row: dict[str, Any], *, today: date | None = None) -> CirculationPlan | None:
    sku = str(row.get("SKU", "")).strip()
    status = str(row.get("Status", "")).strip().lower()
    if not sku or status in ("sold", "pending", "liquidate", "") or "skip" in status:
        return None
    if not status.startswith("listed_"):
        return None

    listed_at = _parse_date(row.get("Listed_At", ""))
    if not listed_at:
        return None

    ref = today or date.today()
    days = (ref - listed_at).days
    current = _parse_channel(row.get("Current_Channel", row.get("Primary_Channel", "")))
    if not current:
        return None

    market_price = _parse_float(row.get("Market_Price_JPY", "0"))
    condition = str(row.get("Condition", "B"))
    cost_jpy = _parse_float(row.get("Cost_JPY", "0"))
    weight_g = max(100.0, _parse_float(row.get("Weight_g", "500"), 500.0))
    product_class = _parse_product_class(row.get("Classification", ""))
    move_count = int(str(row.get("Move_Count", "0") or "0"))
    adjusted = int(_parse_float(row.get("Adjusted_Market_JPY", "0"))) or adjust_market_for_condition(
        market_price, condition
    )

    loss_stop = int(_load_rules().get("economics", {}).get("loss_stop_move_count", 3))
    if move_count >= loss_stop:
        floor = min_viable_list_price(cost_jpy, current, weight_g=weight_g)
        return CirculationPlan(
            sku=sku,
            action=CirculationAction.LIQUIDATE,
            from_channel=current,
            to_channel=None,
            days_listed=days,
            new_price_jpy=max(floor, 500),
            reason=f"滞留{move_count}回 → 損益分岐点¥{floor:,}で整理",
        )

    threshold = days_before_move(current)

    if current == Channel.RAKUMA and days >= days_before_move(Channel.RAKUMA):
        cfg = _load_rules().get("pricing", {})
        discount_pct = float(cfg.get("final_markdown_pct", 0.20) if move_count >= 2 else cfg.get("circulation_discount_pct", 0.10))
        raw = int(adjusted * (1.0 - discount_pct))
        safe = _safe_price(raw, cost_jpy, Channel.RAKUMA, weight_g=weight_g, allow_below_cost=move_count >= 2)
        if safe is None:
            floor = min_viable_list_price(cost_jpy, Channel.RAKUMA, weight_g=weight_g)
            safe = max(floor, 500)
            action = CirculationAction.LIQUIDATE
            reason = f"ラクマ {days}日 → 損益分岐点で整理"
        else:
            action = CirculationAction.FINAL_MARKDOWN if move_count >= 2 else CirculationAction.DISCOUNT
            reason = f"ラクマ {days}日未売 → {'最終値下げ' if move_count >= 2 else '値下げ'}"
        return CirculationPlan(
            sku=sku, action=action, from_channel=current, to_channel=None,
            days_listed=days, new_price_jpy=safe, reason=reason,
        )

    if days < threshold:
        return None

    if current == Channel.EBAY:
        assignment = select_channel(product_class, condition, current_channel=current, is_circulation=True)
        price = calculate_channel_prices(adjusted, condition, assignment.channel, is_circulation=True)
        safe = _safe_price(price.price_jpy, cost_jpy, assignment.channel, weight_g=weight_g)
        if safe is None:
            return None
        return CirculationPlan(
            sku=sku, action=CirculationAction.MOVE_CHANNEL, from_channel=current,
            to_channel=assignment.channel, days_listed=days, new_price_jpy=safe, reason=assignment.reason,
        )

    if current == Channel.MERCARI:
        mercari_price = int(_parse_float(row.get("Mercari_Price_JPY", row.get("Price_JPY", "0"))))
        price = calculate_channel_prices(
            adjusted, condition, Channel.RAKUMA, mercari_price_jpy=mercari_price, is_circulation=True
        )
        safe = _safe_price(price.price_jpy, cost_jpy, Channel.RAKUMA, weight_g=weight_g)
        if safe is None:
            return None
        return CirculationPlan(
            sku=sku, action=CirculationAction.MOVE_CHANNEL, from_channel=current,
            to_channel=Channel.RAKUMA, days_listed=days, new_price_jpy=safe,
            reason="メルカリ 30日未売 → ラクマへミラー",
        )

    return None


def evaluate_all(rows: list[dict[str, Any]], *, today: date | None = None) -> list[CirculationPlan]:
    plans: list[CirculationPlan] = []
    for row in rows:
        plan = evaluate_circulation(row, today=today)
        if plan:
            plans.append(plan)
    return plans
