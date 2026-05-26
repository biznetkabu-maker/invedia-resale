"""リセール相場取得（メルカリ売り切れのみ）。"""
from __future__ import annotations

from dataclasses import dataclass

from lib.resale.mercari_sold_scraper import MercariSoldMarket, fetch_mercari_sold_market


@dataclass(frozen=True)
class ResaleMarketResult:
    success: bool
    price: int = 0
    market_low: int = 0
    market_high: int = 0
    listing_samples: int = 0
    source: str = ""
    error: str = ""


def _from_mercari(result: MercariSoldMarket) -> ResaleMarketResult:
    return ResaleMarketResult(
        success=result.success,
        price=result.price,
        market_low=result.market_low,
        market_high=result.market_high,
        listing_samples=result.listing_samples,
        source=result.source,
        error=result.error,
    )


def fetch_resale_market(query: str) -> ResaleMarketResult:
    """メルカリ売り切れ出品の価格中央値を相場とする。"""
    return _from_mercari(fetch_mercari_sold_market(query))
