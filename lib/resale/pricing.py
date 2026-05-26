"""チャネル別価格設定（Step 2）— 戦略価格。最終価格は economics で下限統合。"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from config.settings import RESALE_RULES_PATH
from lib.resale.channel_router import Channel


@dataclass(frozen=True)
class PriceResult:
    price_jpy: int
    price_usd: str
    strategy: str
    notes: str


@lru_cache(maxsize=1)
def _load_rules() -> dict[str, Any]:
    if not RESALE_RULES_PATH.exists():
        return {}
    data = json.loads(RESALE_RULES_PATH.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _pricing_config() -> dict[str, Any]:
    return _load_rules().get("pricing", {})


def _nearest_psychological(price: float, candidates: list[int]) -> int:
    if price <= 0:
        return 0
    if not candidates:
        return max(100, int(round(price / 100) * 100))
    if price > max(candidates):
        # 高単価帯: ¥xxx,999 形式
        return int(math.ceil(price / 1000) * 1000 - 1)
    return min(candidates, key=lambda p: abs(p - price))


def _normalize_condition(condition: str) -> str:
    c = str(condition).strip().upper().replace("Ａ", "A").replace("Ｂ", "B").replace("Ｃ", "C")
    if c in ("A", "A-", "B", "C"):
        return c
    if c.startswith("A"):
        return "A-"
    return c


def jpy_to_usd(price_jpy: int, *, rate: float | None = None) -> str:
    cfg = _pricing_config()
    usd_rate = rate if rate is not None else float(cfg.get("usd_rate", 0.0067))
    usd = max(0.99, math.ceil(price_jpy * usd_rate * 100) / 100 - 0.01)
    return f"{usd:.2f}"


def calculate_ebay_price(adjusted_market_jpy: float, condition: str) -> PriceResult:
    """実効相場 × 1.5〜2.5（美品は強気）。"""
    cfg = _pricing_config()
    multipliers = cfg.get("ebay_multipliers", {"A": 2.5, "A-": 2.0, "default": 1.5})
    cond = _normalize_condition(condition)
    mult = float(multipliers.get(cond, multipliers.get("default", 1.5)))
    raw = adjusted_market_jpy * mult
    price_jpy = int(math.ceil(raw / 100) * 100)
    return PriceResult(
        price_jpy=price_jpy,
        price_usd=jpy_to_usd(price_jpy),
        strategy=f"実効相場×{mult}（状態{cond}）",
        notes="海外プレミア",
    )


def calculate_mercari_price(adjusted_market_jpy: float, *, discount_pct: float | None = None) -> PriceResult:
    """実効相場のど真ん中〜やや下・心理価格帯。"""
    cfg = _pricing_config()
    discount = discount_pct if discount_pct is not None else float(cfg.get("mercari_discount_pct", 0.03))
    psych = [int(p) for p in cfg.get("psychological_prices", [])]
    raw = adjusted_market_jpy * (1.0 - discount)
    price_jpy = _nearest_psychological(raw, psych)
    return PriceResult(
        price_jpy=price_jpy,
        price_usd="",
        strategy=f"実効相場×{1 - discount:.0%} → 心理価格",
        notes="回転重視",
    )


def calculate_rakuma_price(mercari_price_jpy: int, *, premium_pct: float | None = None) -> PriceResult:
    """メルカリ価格 + 5〜10%。"""
    cfg = _pricing_config()
    premium = premium_pct if premium_pct is not None else float(cfg.get("rakuma_premium_pct", 0.08))
    raw = mercari_price_jpy * (1.0 + premium)
    price_jpy = int(math.ceil(raw / 100) * 100)
    return PriceResult(
        price_jpy=price_jpy,
        price_usd="",
        strategy=f"メルカリ+{premium:.0%}",
        notes="手数料差確保",
    )


def calculate_strategy_prices(adjusted_market_jpy: float, condition: str) -> dict[str, PriceResult]:
    """全チャネルの戦略価格（下限統合前）。"""
    mercari = calculate_mercari_price(adjusted_market_jpy)
    return {
        "ebay": calculate_ebay_price(adjusted_market_jpy, condition),
        "mercari": mercari,
        "rakuma": calculate_rakuma_price(mercari.price_jpy),
    }


def calculate_channel_prices(
    adjusted_market_jpy: float,
    condition: str,
    channel: Channel,
    *,
    mercari_price_jpy: int | None = None,
    is_circulation: bool = False,
) -> PriceResult:
    """循環用の戦略価格（値下げ反映）。"""
    cfg = _pricing_config()
    market = adjusted_market_jpy
    if is_circulation:
        discount = float(cfg.get("circulation_discount_pct", 0.10))
        market = adjusted_market_jpy * (1.0 - discount)

    if channel == Channel.EBAY:
        return calculate_ebay_price(market, condition)
    if channel == Channel.RAKUMA:
        base = mercari_price_jpy or int(market)
        return calculate_rakuma_price(base)
    return calculate_mercari_price(market)


def clear_pricing_cache() -> None:
    _load_rules.cache_clear()
