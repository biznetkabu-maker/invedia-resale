"""スクレイパー設定（config/scraper_selectors.json）の読み込み。"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from config.settings import SCRAPER_SELECTORS_PATH


@dataclass(frozen=True)
class ScraperDefaults:
    search_words: int
    price_min: int
    price_max: int
    default_weight_g: int
    jan_regex: str


@dataclass(frozen=True)
class ScraperSource:
    name: str
    url_template: str
    price_selectors: tuple[str, ...]
    weight_regex: str
    enabled: bool = True

    def build_url(self, encoded_query: str) -> str:
        return self.url_template.format(query=encoded_query)


@dataclass(frozen=True)
class ScraperConfig:
    defaults: ScraperDefaults
    sources: tuple[ScraperSource, ...]


def _parse_defaults(raw: dict[str, Any]) -> ScraperDefaults:
    return ScraperDefaults(
        search_words=int(raw.get("search_words", 5)),
        price_min=int(raw.get("price_min", 50)),
        price_max=int(raw.get("price_max", 500_000)),
        default_weight_g=int(raw.get("default_weight_g", 200)),
        jan_regex=str(raw.get("jan_regex", r"4[59]\d{11}")),
    )


def _parse_sources(raw_list: list[dict[str, Any]]) -> tuple[ScraperSource, ...]:
    sources: list[ScraperSource] = []
    for item in raw_list:
        if not item.get("enabled", True):
            continue
        name = str(item.get("name", "")).strip()
        url = str(item.get("url_template", "")).strip()
        selectors = item.get("price_selectors", [])
        if not name or not url or not selectors:
            continue
        if "{query}" not in url:
            continue
        sources.append(
            ScraperSource(
                name=name,
                url_template=url,
                price_selectors=tuple(str(s) for s in selectors if str(s).strip()),
                weight_regex=str(
                    item.get("weight_regex", r"(\d{2,4})\s?(g|ml|グラム|ミリリットル|kg)")
                ),
            )
        )
    return tuple(sources)


@lru_cache(maxsize=1)
def load_scraper_config() -> ScraperConfig:
    path = SCRAPER_SELECTORS_PATH
    if not path.exists():
        raise FileNotFoundError(f"スクレイパー設定がありません: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    defaults = _parse_defaults(data.get("defaults", {}))
    sources = _parse_sources(data.get("sources", []))
    if not sources:
        raise ValueError("有効な sources が scraper_selectors.json にありません")
    return ScraperConfig(defaults=defaults, sources=sources)


def reload_scraper_config() -> ScraperConfig:
    load_scraper_config.cache_clear()
    return load_scraper_config()


def compile_weight_pattern(regex: str) -> re.Pattern[str]:
    return re.compile(regex, re.IGNORECASE)
