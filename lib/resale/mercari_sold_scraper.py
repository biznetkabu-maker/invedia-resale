"""メルカリ売り切れ相場の取得（DPoP API）。"""
from __future__ import annotations

import json
import logging
import os
import statistics
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import requests

from config.settings import REQUEST_TIMEOUT, SCRAPER_USER_AGENT
from lib.resale.outlier import filter_price_outliers
from lib.resale.mercari_dpop import generate_dpop
from lib.sku import clean_product_title

logger = logging.getLogger("invedia")

SEARCH_URL = "https://api.mercari.jp/v2/entities:search"
CONFIG_PATH = Path(__file__).resolve().parent.parent.parent / "config" / "mercari_scrape.json"

DEFAULT_PAGE_SIZE = 30
DEFAULT_MAX_PAGES = 1
DEFAULT_MIN_PRICE = 100
DEFAULT_MAX_PRICE = 500_000


@dataclass(frozen=True)
class MercariSoldMarket:
    success: bool
    price: int = 0
    market_low: int = 0
    market_high: int = 0
    listing_samples: int = 0
    source: str = "mercari_sold"
    error: str = ""
    prices: tuple[int, ...] = ()


@lru_cache(maxsize=1)
def _load_config() -> dict[str, Any]:
    if not CONFIG_PATH.exists():
        return {}
    data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _cfg_int(key: str, default: int) -> int:
    env_key = f"MERCARI_SOLD_{key.upper()}"
    raw = os.environ.get(env_key, "").strip()
    if raw.isdigit():
        return int(raw)
    cfg = _load_config()
    val = cfg.get(key, default)
    return int(val) if val is not None else default


def _normalize_query(query: str) -> str:
    clean = clean_product_title(query)
    max_words = _cfg_int("search_words", 8)
    return " ".join(clean.split()[:max_words]).strip()


def _build_payload(keyword: str, *, page_token: str) -> dict[str, Any]:
    page_size = _cfg_int("page_size", DEFAULT_PAGE_SIZE)
    return {
        "userId": f"invedia_{uuid.uuid4()}",
        "pageSize": page_size,
        "pageToken": page_token,
        "searchSessionId": str(uuid.uuid4()),
        "indexRouting": "INDEX_ROUTING_UNSPECIFIED",
        "searchCondition": {
            "keyword": keyword,
            "sort": "SORT_CREATED_TIME",
            "order": "ORDER_DESC",
            "status": ["STATUS_SOLD_OUT"],
            "excludeKeyword": "",
        },
        "withAuction": True,
        "defaultDatasets": ["DATASET_TYPE_MERCARI", "DATASET_TYPE_BEYOND"],
    }


def _extract_prices(items: list[dict[str, Any]]) -> list[int]:
    min_p = _cfg_int("min_price", DEFAULT_MIN_PRICE)
    max_p = _cfg_int("max_price", DEFAULT_MAX_PRICE)
    prices: list[int] = []
    for item in items:
        try:
            val = int(item.get("price", 0))
        except (TypeError, ValueError):
            continue
        if min_p <= val <= max_p:
            prices.append(val)
    return prices


def _cfg_float(key: str, default: float) -> float:
    env_key = f"MERCARI_SOLD_{key.upper()}"
    raw = os.environ.get(env_key, "").strip()
    if raw:
        try:
            return float(raw)
        except ValueError:
            pass
    cfg = _load_config()
    val = cfg.get(key, default)
    return float(val) if val is not None else default


def _summarize_prices(prices: list[int]) -> tuple[int, int, int, tuple[int, ...]]:
    iqr_mult = _cfg_float("outlier_iqr_multiplier", 1.5)
    min_samples = _cfg_int("outlier_min_samples", 4)
    filtered = filter_price_outliers(prices, iqr_multiplier=iqr_mult, min_samples=min_samples)
    median = int(statistics.median(filtered))
    return median, min(filtered), max(filtered), tuple(filtered)


def _page_token(page: int) -> str:
    return f"v1:{page}"


def fetch_mercari_sold_market(query: str) -> MercariSoldMarket:
    """売り切れ出品の価格分布から相場（中央値）を返す。"""
    keyword = _normalize_query(query)
    if not keyword:
        return MercariSoldMarket(False, error="検索語が空です")

    max_pages = max(1, _cfg_int("max_pages", DEFAULT_MAX_PAGES))
    all_prices: list[int] = []
    page_token = _page_token(0)
    errors: list[str] = []

    use_mercari_ua = os.environ.get("MERCARI_SOLD_USER_AGENT", "python-mercari").strip()
    user_agent = use_mercari_ua or SCRAPER_USER_AGENT

    for page_idx in range(max_pages):
        payload = _build_payload(keyword, page_token=page_token)
        dpop = generate_dpop(method="POST", url=SEARCH_URL)
        headers = {
            "DPOP": dpop,
            "X-Platform": "web",
            "Accept": "*/*",
            "Accept-Encoding": "deflate, gzip",
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": user_agent,
        }
        try:
            resp = requests.post(
                SEARCH_URL,
                headers=headers,
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                timeout=REQUEST_TIMEOUT,
            )
            if resp.status_code != 200:
                errors.append(f"HTTP {resp.status_code}: {resp.text[:120]}")
                break
            body = resp.json()
        except requests.RequestException as exc:
            errors.append(str(exc))
            break

        items = body.get("items") or []
        page_prices = _extract_prices(items)
        all_prices.extend(page_prices)

        next_token = str((body.get("meta") or {}).get("nextPageToken", "")).strip()
        if not next_token or not items:
            break
        page_token = next_token
        if page_idx + 1 >= max_pages:
            break

    if not all_prices:
        msg = "; ".join(errors) if errors else "売り切れ出品が見つかりません"
        logger.warning("mercari sold market failed %s -> %s", keyword[:40], msg)
        return MercariSoldMarket(False, error=msg)

    median, low, high, filtered = _summarize_prices(all_prices)
    removed = len(all_prices) - len(filtered)
    if removed > 0:
        logger.info(
            "mercari sold outlier filter %s removed=%s kept=%s",
            keyword[:40],
            removed,
            len(filtered),
        )
    logger.info(
        "mercari sold ok %s median=¥%s samples=%s",
        keyword[:40],
        f"{median:,}",
        len(filtered),
    )
    return MercariSoldMarket(
        success=True,
        price=median,
        market_low=low,
        market_high=high,
        listing_samples=len(filtered),
        prices=filtered,
    )


def clear_mercari_scrape_cache() -> None:
    _load_config.cache_clear()
