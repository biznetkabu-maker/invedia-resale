"""国内 EC サイトから JAN・価格・重量を取得（設定ファイル駆動）。"""
from __future__ import annotations

import logging
import re
import statistics
import threading
import urllib.parse
from collections import Counter
from dataclasses import dataclass
from typing import Any

import requests
from bs4 import BeautifulSoup

from config.settings import REQUEST_TIMEOUT, SCRAPER_USER_AGENT
from lib.scraper_config import ScraperConfig, ScraperSource, load_scraper_config
from lib.sku import clean_product_title

logger = logging.getLogger("invedia")
_HEADERS = {"User-Agent": SCRAPER_USER_AGENT}

_thread_local = threading.local()


@dataclass
class ScrapeResult:
    success: bool
    data: dict[str, Any] | None = None
    error: str = ""
    source: str = ""


def _get_session() -> requests.Session:
    if not hasattr(_thread_local, "session"):
        _thread_local.session = requests.Session()
        _thread_local.session.headers.update(_HEADERS)
    return _thread_local.session


def is_valid_jan(code: str) -> bool:
    if len(code) != 13 or not code.isdigit():
        return False
    digits = [int(c) for c in code]
    checksum = (10 - sum(digits[i] * (3 if i % 2 else 1) for i in range(12)) % 10) % 10
    return checksum == digits[12]


def _pick_jan(jans: list[str]) -> str | None:
    valid = [j for j in jans if is_valid_jan(j)]
    if not valid:
        return None
    return Counter(valid).most_common(1)[0][0]


def _extract_prices(
    html: str,
    selectors: tuple[str, ...],
    *,
    price_min: int,
    price_max: int,
) -> tuple[list[int], str]:
    """(prices, used_selector)"""
    soup = BeautifulSoup(html, "html.parser")
    for selector in selectors:
        prices: list[int] = []
        for el in soup.select(selector):
            digits = re.sub(r"\D", "", el.get_text())
            if not digits:
                continue
            val = int(digits)
            if price_min <= val <= price_max:
                prices.append(val)
        if prices:
            return prices, selector
    return [], ""


def _parse_weight(html: str, pattern: re.Pattern[str], default_g: int) -> int:
    match = pattern.search(html)
    if not match:
        return default_g
    value = int(match.group(1))
    unit = match.group(2).lower()
    return value * 1000 if unit == "kg" else value


def _parse_listing(
    html: str,
    url: str,
    source: ScraperSource,
    config: ScraperConfig,
) -> ScrapeResult:
    jan_re = re.compile(config.defaults.jan_regex)
    jans = jan_re.findall(html)
    jan = _pick_jan(jans)
    if not jan:
        return ScrapeResult(False, error="有効なJANが見つかりません", source=source.name)

    prices, used_sel = _extract_prices(
        html,
        source.price_selectors,
        price_min=config.defaults.price_min,
        price_max=config.defaults.price_max,
    )
    if not prices:
        tried = ", ".join(source.price_selectors)
        return ScrapeResult(
            False,
            error=f"価格が見つかりません (selectors: {tried})",
            source=source.name,
        )

    try:
        price = int(statistics.median(prices[:10]))
    except statistics.StatisticsError:
        price = prices[0]

    sample = prices[:10]
    weight_pat = re.compile(source.weight_regex, re.IGNORECASE)
    return ScrapeResult(
        True,
        data={
            "jan": jan,
            "price": price,
            "weight": _parse_weight(html, weight_pat, config.defaults.default_weight_g),
            "url": url,
            "source": source.name,
            "price_selector": used_sel,
            "listing_samples": len(sample),
            "market_low": min(sample),
            "market_high": max(sample),
        },
        source=source.name,
    )


def fetch_web_data(
    query: str,
    *,
    config: ScraperConfig | None = None,
) -> ScrapeResult:
    cfg = config or load_scraper_config()
    clean_q = clean_product_title(query)
    search_term = " ".join(clean_q.split()[: cfg.defaults.search_words])
    if not search_term:
        return ScrapeResult(False, error="検索語が空です")

    session = _get_session()
    encoded = urllib.parse.quote(search_term)
    errors: list[str] = []

    for source in cfg.sources:
        url = source.build_url(encoded)
        try:
            res = session.get(url, timeout=REQUEST_TIMEOUT)
            if res.status_code != 200:
                errors.append(f"{source.name}: HTTP {res.status_code}")
                continue
            result = _parse_listing(res.text, url, source, cfg)
            if result.success:
                logger.info(
                    "scrape ok %s %s selector=%s",
                    source.name,
                    search_term[:40],
                    result.data.get("price_selector", ""),
                )
                return result
            errors.append(f"{source.name}: {result.error}")
        except requests.RequestException as exc:
            errors.append(f"{source.name}: {exc}")
            logger.warning("scrape error %s %s", source.name, exc)

    msg = "; ".join(errors) if errors else "全ソース失敗"
    logger.warning("scrape failed %s -> %s", search_term[:40], msg)
    return ScrapeResult(False, error=msg)


def fetch_web_data_legacy(query: str) -> dict[str, Any] | None:
    r = fetch_web_data(query)
    return r.data if r.success else None
