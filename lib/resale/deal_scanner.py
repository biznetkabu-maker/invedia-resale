"""仕入れ候補キーワードの相場スキャン（個別商品発見ではなく市場チェック）。"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from config.settings import RESALE_RULES_PATH
from lib.resale.economics import adjust_market_for_condition, max_viable_buy_price
from lib.resale.channel_router import Channel
from lib.resale.market_research import fetch_resale_market

WATCH_PATH = RESALE_RULES_PATH.parent / "resale_watchlist.json"

DEAL_SCAN_HEADER = [
    "Scanned_At",
    "Keyword",
    "Condition",
    "Channel",
    "Market_Median_JPY",
    "Max_Buy_JPY",
    "Listing_Samples",
    "Target_Cost_JPY",
    "Note",
]


@dataclass(frozen=True)
class DealCandidate:
    keyword: str
    market_median: int
    max_buy: int
    listing_samples: int
    channel: str
    note: str
    condition: str = "B"
    target_cost_jpy: int = 0
    scanned_at: str = ""


@lru_cache(maxsize=1)
def _load_watchlist() -> list[dict]:
    if not WATCH_PATH.exists():
        return []
    data = json.loads(WATCH_PATH.read_text(encoding="utf-8"))
    return list(data.get("keywords", []))


def deal_candidates_to_rows(candidates: list[DealCandidate]) -> list[list]:
    rows: list[list] = []
    for c in candidates:
        rows.append(
            [
                c.scanned_at or datetime.now().isoformat(timespec="seconds"),
                c.keyword,
                c.condition,
                c.channel,
                c.market_median,
                c.max_buy,
                c.listing_samples,
                c.target_cost_jpy,
                c.note,
            ]
        )
    return rows


def scan_watchlist(*, dry_run: bool = False) -> list[DealCandidate]:
    results: list[DealCandidate] = []
    scanned_at = datetime.now().isoformat(timespec="seconds")
    for item in _load_watchlist():
        keyword = str(item.get("keyword", "")).strip()
        if not keyword:
            continue
        condition = str(item.get("condition", "B"))
        channel = Channel(str(item.get("channel", "mercari")))
        target_cost = int(item.get("target_cost_jpy", 0))

        if dry_run:
            results.append(
                DealCandidate(
                    keyword, 0, 0, 0, channel.value, "dry-run", condition, target_cost, scanned_at
                )
            )
            continue

        scrape = fetch_resale_market(keyword)
        if not scrape.success:
            results.append(
                DealCandidate(
                    keyword, 0, 0, 0, channel.value, scrape.error or "NG", condition, target_cost, scanned_at
                )
            )
            continue

        median = scrape.price
        samples = scrape.listing_samples
        adjusted = adjust_market_for_condition(median, condition)
        max_buy = max_viable_buy_price(adjusted, channel)
        note = "仕入れ余地あり" if target_cost <= 0 or target_cost <= max_buy else "相場高め"

        results.append(
            DealCandidate(
                keyword, median, max_buy, samples, channel.value, note, condition, target_cost, scanned_at
            )
        )
    return results
