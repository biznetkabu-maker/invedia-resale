"""仕入れ判断スコア（需要予測ではなく、買っていいかの基準）。"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from typing import Any

from config.settings import RESALE_RULES_PATH
from lib.resale.channel_router import Channel
from lib.resale.classifier import ProductClass
from lib.resale.economics import (
    ArbitrageDecision,
    adjust_market_for_condition,
    max_viable_buy_price,
)


class BuyGrade(str, Enum):
    A = "A"  # 仕入れ推奨
    B = "B"  # 要確認（写真・真贋・状態）
    C = "C"  # 見送り


@dataclass(frozen=True)
class ProcurementAssessment:
    score: int
    grade: BuyGrade
    reasons: tuple[str, ...]
    spread_pct: float
    product_type: str


@lru_cache(maxsize=1)
def _load_rules() -> dict[str, Any]:
    if not RESALE_RULES_PATH.exists():
        return {}
    data = json.loads(RESALE_RULES_PATH.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _procurement_config() -> dict[str, Any]:
    return _load_rules().get("procurement", {})


def detect_product_type(title: str, brand: str = "") -> str:
    """商材タイプ推定（主軸/サブ）。"""
    cfg = _procurement_config().get("product_type_keywords", {})
    combined = f"{title} {brand}".lower()
    for ptype, keywords in cfg.items():
        for kw in keywords:
            if kw.lower() in combined:
                return ptype
    return "other"


def _brand_demand_score(brand: str, product_class: ProductClass) -> tuple[int, str]:
    cfg = _procurement_config()
    tiers = cfg.get("brand_demand_tiers", {})
    upper = brand.upper()

    for tier_name, tier_cfg in tiers.items():
        brands = [b.upper() for b in tier_cfg.get("brands", [])]
        if upper and any(b in upper or upper in b for b in brands):
            pts = int(tier_cfg.get("score", 10))
            return pts, f"ブランド需要:{tier_name}"

    class_scores = cfg.get("classification_demand_score", {
        "high_brand": 14,
        "vintage": 12,
        "accessory_925": 13,
        "middle_brand": 10,
        "unknown": 4,
    })
    pts = int(class_scores.get(product_class.value, 4))
    return pts, f"分類需要:{product_class.value}"


def _product_type_score(product_type: str) -> tuple[int, str]:
    cfg = _procurement_config().get("product_type_scores", {
        "brand_bag": 10,
        "brand_wallet": 9,
        "brand_accessory": 9,
        "game": 6,
        "camera": 6,
        "other": 3,
    })
    pts = int(cfg.get(product_type, 3))
    return pts, f"商材:{product_type}"


def _liquidity_score(
    listing_samples: int,
    *,
    market_low: int = 0,
    market_high: int = 0,
    market_median: int = 0,
) -> tuple[int, str]:
    """需要予測ではなく「相場データの厚み」。"""
    cfg = _procurement_config().get("liquidity", {})
    if listing_samples <= 0:
        return int(cfg.get("unknown_score", 3)), "相場サンプルなし"

    min_samples = int(cfg.get("min_samples_good", 5))
    if listing_samples >= min_samples:
        pts = int(cfg.get("good_score", 10))
    elif listing_samples >= 2:
        pts = int(cfg.get("fair_score", 6))
    else:
        pts = int(cfg.get("thin_score", 3))

    note = f"相場サンプル{listing_samples}件"
    if market_low > 0 and market_high > 0 and market_median > 0:
        spread = (market_high - market_low) / market_median
        max_spread = float(cfg.get("max_spread_pct", 0.5))
        if spread > max_spread:
            pts = max(1, pts - 3)
            note += f"; 価格バラつき大({spread:.0%})"
    return pts, note


def _spread_score(cost_jpy: float, max_buy: int) -> tuple[int, float, str]:
    cfg = _procurement_config()
    if cost_jpy <= 0 or max_buy <= 0:
        return 0, 0.0, "仕入れ値/上限不明"

    spread_pct = (max_buy - cost_jpy) / cost_jpy
    min_spread = float(cfg.get("min_spread_pct", 0.25))
    ideal_spread = float(cfg.get("ideal_spread_pct", 0.50))

    if spread_pct < min_spread:
        return 0, spread_pct, f"仕入れ余地不足({spread_pct:.0%})"

    if spread_pct >= ideal_spread:
        return 35, spread_pct, f"仕入れ余地◎({spread_pct:.0%})"

    ratio = (spread_pct - min_spread) / (ideal_spread - min_spread)
    pts = int(20 + ratio * 15)
    return pts, spread_pct, f"仕入れ余地○({spread_pct:.0%})"


def _condition_score(condition: str, channel: Channel) -> tuple[int, str]:
    c = condition.strip().upper()
    if channel == Channel.EBAY and c in ("A", "A-"):
        return 10, "eBay向き状態"
    if c in ("A", "A-", "B"):
        return 7, "国内回転可"
    return 4, "状態C（回転遅め）"


def assess_procurement(
    *,
    title_jp: str,
    brand: str,
    product_class: ProductClass,
    condition: str,
    cost_jpy: float,
    market_price_jpy: float,
    channel: Channel,
    profit_jpy: int = 0,
    margin_pct: float = 0.0,
    economics_decision: ArbitrageDecision = ArbitrageDecision.SKIP,
    listing_samples: int = 0,
    market_low: int = 0,
    market_high: int = 0,
) -> ProcurementAssessment:
    """
    仕入れ判断スコア（0〜100）。

    需要予測はしない。中古で取れる「価格差・相場の厚み・ブランド・状態」だけ見る。
    """
    cfg = _procurement_config()
    grade_a = int(cfg.get("grade_a_min_score", 70))
    grade_b = int(cfg.get("grade_b_min_score", 45))

    reasons: list[str] = []
    score = 0

    if market_price_jpy <= 0:
        return ProcurementAssessment(
            score=0,
            grade=BuyGrade.C,
            reasons=("相場未取得",),
            spread_pct=0.0,
            product_type=detect_product_type(title_jp, brand),
        )

    adjusted = adjust_market_for_condition(market_price_jpy, condition)
    max_buy = max_viable_buy_price(adjusted, channel)

    s, spread_pct, msg = _spread_score(cost_jpy, max_buy)
    score += s
    reasons.append(msg)

    if economics_decision == ArbitrageDecision.GO:
        score += 25
        reasons.append(f"出品利益OK ¥{profit_jpy:,}({margin_pct:.1f}%)")
    elif economics_decision == ArbitrageDecision.REVIEW:
        score += 12
        reasons.append(f"出品薄利 ¥{profit_jpy:,}({margin_pct:.1f}%)")
    else:
        reasons.append("出品利益NG")

    b_pts, b_msg = _brand_demand_score(brand, product_class)
    score += b_pts
    reasons.append(b_msg)

    product_type = detect_product_type(title_jp, brand)
    p_pts, p_msg = _product_type_score(product_type)
    score += p_pts
    reasons.append(p_msg)

    liq_pts, liq_msg = _liquidity_score(
        listing_samples,
        market_low=market_low,
        market_high=market_high,
        market_median=adjusted,
    )
    score += liq_pts
    reasons.append(liq_msg)

    c_pts, c_msg = _condition_score(condition, channel)
    score += c_pts
    reasons.append(c_msg)

    score = max(0, min(100, score))

    if economics_decision == ArbitrageDecision.SKIP or score < grade_b:
        grade = BuyGrade.C
    elif score >= grade_a and economics_decision == ArbitrageDecision.GO:
        grade = BuyGrade.A
    else:
        grade = BuyGrade.B

    return ProcurementAssessment(
        score=score,
        grade=grade,
        reasons=tuple(reasons),
        spread_pct=spread_pct,
        product_type=product_type,
    )


def format_buy_checklist(grade: BuyGrade) -> str:
    """仕入れ現場用の短いチェックリスト。"""
    checks = _procurement_config().get("buy_checklist", {})
    items = checks.get(grade.value, [])
    return " / ".join(items)


def clear_procurement_cache() -> None:
    _load_rules.cache_clear()
