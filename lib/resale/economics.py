"""中古転売の損益・仕入れ可否・出品下限を計算。"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from typing import Any

from config.settings import RESALE_RULES_PATH
from lib.resale.channel_router import Channel


class ArbitrageDecision(str, Enum):
    GO = "Go"
    REVIEW = "Review"
    SKIP = "Skip"


@dataclass(frozen=True)
class ChannelEconomics:
    fee_rate: float
    shipping_jpy: int
    payment_fee_rate: float = 0.0


@dataclass(frozen=True)
class ProfitAnalysis:
    list_price_jpy: int
    net_proceeds_jpy: int
    total_cost_jpy: int
    profit_jpy: int
    margin_pct: float
    decision: ArbitrageDecision
    reason: str


@lru_cache(maxsize=1)
def _load_rules() -> dict[str, Any]:
    if not RESALE_RULES_PATH.exists():
        return {}
    data = json.loads(RESALE_RULES_PATH.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _economics_config() -> dict[str, Any]:
    return _load_rules().get("economics", {})


def _normalize_condition(condition: str) -> str:
    c = str(condition).strip().upper().replace("Ａ", "A").replace("Ｂ", "B").replace("Ｃ", "C")
    if c in ("A", "A-", "B", "C"):
        return c
    if c.startswith("A"):
        return "A-"
    return c


def channel_economics(channel: Channel) -> ChannelEconomics:
    cfg = _economics_config().get("channel_costs", {}).get(channel.value, {})
    defaults = {
        Channel.EBAY: ChannelEconomics(fee_rate=0.15, shipping_jpy=2800),
        Channel.MERCARI: ChannelEconomics(fee_rate=0.10, shipping_jpy=750),
        Channel.RAKUMA: ChannelEconomics(fee_rate=0.06, shipping_jpy=750),
    }
    base = defaults[channel]
    return ChannelEconomics(
        fee_rate=float(cfg.get("fee_rate", base.fee_rate)),
        shipping_jpy=int(cfg.get("shipping_jpy", base.shipping_jpy)),
        payment_fee_rate=float(cfg.get("payment_fee_rate", base.payment_fee_rate)),
    )


def shipping_for_weight(channel: Channel, weight_g: float) -> int:
    econ = channel_economics(channel)
    base = econ.shipping_jpy
    extra_per = int(_economics_config().get("weight_shipping_extra_per_500g", 150))
    if weight_g <= 500:
        return base
    extra = math.ceil((weight_g - 500) / 500) * extra_per
    return base + extra


def adjust_market_for_condition(market_price_jpy: float, condition: str) -> int:
    """状態に応じた実効相場（同一商品の状態差を反映）。"""
    factors = _economics_config().get(
        "condition_market_factors",
        {"A": 1.0, "A-": 0.92, "B": 0.82, "C": 0.68},
    )
    cond = _normalize_condition(condition)
    factor = float(factors.get(cond, factors.get("B", 0.82)))
    return max(0, int(round(market_price_jpy * factor)))


def total_acquisition_cost(cost_jpy: float, *, packaging_jpy: int | None = None) -> int:
    pack = packaging_jpy if packaging_jpy is not None else int(_economics_config().get("packaging_jpy", 100))
    return int(cost_jpy) + pack


def net_proceeds(list_price_jpy: int, channel: Channel, *, weight_g: float = 500) -> int:
    """出品価格から手数料・送料を引いた手取り。"""
    if list_price_jpy <= 0:
        return 0
    econ = channel_economics(channel)
    shipping = shipping_for_weight(channel, weight_g)
    platform_fee = int(list_price_jpy * econ.fee_rate)
    payment_fee = int(list_price_jpy * econ.payment_fee_rate)
    return list_price_jpy - platform_fee - payment_fee - shipping


def calculate_profit(
    cost_jpy: float,
    list_price_jpy: int,
    channel: Channel,
    *,
    weight_g: float = 500,
) -> tuple[int, float]:
    """(profit_jpy, margin_pct)"""
    if list_price_jpy <= 0:
        return 0, 0.0
    proceeds = net_proceeds(list_price_jpy, channel, weight_g=weight_g)
    cost_total = total_acquisition_cost(cost_jpy)
    profit = proceeds - cost_total
    margin = (profit / list_price_jpy) * 100 if list_price_jpy > 0 else 0.0
    return profit, margin


def min_viable_list_price(
    cost_jpy: float,
    channel: Channel,
    *,
    weight_g: float = 500,
    min_profit_jpy: int | None = None,
    min_margin_pct: float | None = None,
) -> int:
    """最低限この価格以上でないと赤字になる出品下限。"""
    cfg = _economics_config()
    target_profit = min_profit_jpy if min_profit_jpy is not None else int(cfg.get("min_profit_jpy", 1500))
    target_margin = min_margin_pct if min_margin_pct is not None else float(cfg.get("min_margin_pct", 12.0))
    cost_total = total_acquisition_cost(cost_jpy)
    required = cost_total + target_profit

    econ = channel_economics(channel)
    shipping = shipping_for_weight(channel, weight_g)
    effective_fee = econ.fee_rate + econ.payment_fee_rate

    # price - price*fee - shipping >= required  →  price >= (required + shipping) / (1 - fee)
    floor_by_profit = math.ceil((required + shipping) / (1.0 - effective_fee))
    # margin >= target_margin
    floor_by_margin = math.ceil((cost_total + shipping) / (1.0 - effective_fee - target_margin / 100.0))

    return max(floor_by_profit, floor_by_margin, 0)


def max_viable_buy_price(
    adjusted_market_jpy: int,
    channel: Channel,
    *,
    weight_g: float = 500,
) -> int:
    """この価格以下なら仕入れ余地あり（逆算）。"""
    cfg = _economics_config()
    ratio = float(cfg.get("max_buy_ratio", 0.65))
    list_estimate = adjusted_market_jpy
    proceeds = net_proceeds(list_estimate, channel, weight_g=weight_g)
    min_profit = int(cfg.get("min_profit_jpy", 1500))
    max_cost = proceeds - min_profit - int(cfg.get("packaging_jpy", 100))
    ratio_cap = int(adjusted_market_jpy * ratio)
    return max(0, min(max_cost, ratio_cap))


def decide_arbitrage(profit_jpy: int, margin_pct: float) -> tuple[ArbitrageDecision, str]:
    cfg = _economics_config()
    min_profit = int(cfg.get("min_profit_jpy", 1500))
    min_margin = float(cfg.get("min_margin_pct", 12.0))
    review_margin = float(cfg.get("review_margin_pct", 8.0))

    if profit_jpy < 0:
        return ArbitrageDecision.SKIP, f"赤字 ¥{profit_jpy:,}（margin {margin_pct:.1f}%）"
    if profit_jpy >= min_profit and margin_pct >= min_margin:
        return ArbitrageDecision.GO, f"利益 ¥{profit_jpy:,} / {margin_pct:.1f}%"
    if profit_jpy > 0 and margin_pct >= review_margin:
        return ArbitrageDecision.REVIEW, f"薄利 ¥{profit_jpy:,} / {margin_pct:.1f}%"
    return ArbitrageDecision.SKIP, f"利益不足 ¥{profit_jpy:,} / {margin_pct:.1f}%"


def analyze_listing(
    cost_jpy: float,
    list_price_jpy: int,
    channel: Channel,
    *,
    weight_g: float = 500,
    adjusted_market_jpy: int | None = None,
) -> ProfitAnalysis:
    profit, margin = calculate_profit(cost_jpy, list_price_jpy, channel, weight_g=weight_g)
    decision, reason = decide_arbitrage(profit, margin)

    if adjusted_market_jpy and channel != Channel.EBAY and list_price_jpy > adjusted_market_jpy * 1.05:
        decision = ArbitrageDecision.SKIP
        reason = f"相場超過 ¥{list_price_jpy:,} > 実効相場 ¥{adjusted_market_jpy:,}"

    return ProfitAnalysis(
        list_price_jpy=list_price_jpy,
        net_proceeds_jpy=net_proceeds(list_price_jpy, channel, weight_g=weight_g),
        total_cost_jpy=total_acquisition_cost(cost_jpy),
        profit_jpy=profit,
        margin_pct=margin,
        decision=decision,
        reason=reason,
    )


def is_purchase_viable(
    cost_jpy: float,
    market_price_jpy: float,
    condition: str,
    channel: Channel,
    *,
    weight_g: float = 500,
) -> tuple[bool, str]:
    """仕入れ時点での価格差チェック。"""
    if market_price_jpy <= 0:
        return False, "相場未取得"
    adjusted = adjust_market_for_condition(market_price_jpy, condition)
    max_buy = max_viable_buy_price(adjusted, channel, weight_g=weight_g)
    if cost_jpy <= 0:
        return False, "仕入れ値未入力"
    if cost_jpy > adjusted:
        return False, f"仕入れ¥{int(cost_jpy):,} > 実効相場¥{adjusted:,}"
    if cost_jpy > max_buy:
        return False, f"仕入れ¥{int(cost_jpy):,} > 上限¥{max_buy:,}（利益確保不可）"
    return True, f"仕入れ余地 ¥{max_buy - int(cost_jpy):,}"


def apply_price_floor(
    strategy_price_jpy: int,
    cost_jpy: float,
    channel: Channel,
    adjusted_market_jpy: int,
    *,
    weight_g: float = 500,
) -> tuple[int, str]:
    """戦略価格と赤字回避下限を統合。0 = 出品不可。"""
    floor = min_viable_list_price(cost_jpy, channel, weight_g=weight_g)

    if channel == Channel.EBAY:
        final = max(strategy_price_jpy, floor)
        return final, "eBayプレミア"

    cap = adjusted_market_jpy
    final = min(strategy_price_jpy, cap)
    if final < floor:
        return 0, f"相場内で利益確保不可（下限¥{floor:,} > 上限¥{cap:,}）"
    return final, "国内相場内"


def clear_economics_cache() -> None:
    _load_rules.cache_clear()
