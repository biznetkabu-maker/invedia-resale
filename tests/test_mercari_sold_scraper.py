"""メルカリ売り切れ相場スクレイパーのテスト。"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from lib.resale.market_research import fetch_resale_market
from lib.resale.mercari_dpop import generate_dpop
from lib.resale.mercari_sold_scraper import fetch_mercari_sold_market


SAMPLE_RESPONSE = {
    "items": [
        {"id": "m1", "name": "COACH bag", "price": 5000, "status": "ITEM_STATUS_SOLD_OUT"},
        {"id": "m2", "name": "COACH bag2", "price": 7000, "status": "ITEM_STATUS_SOLD_OUT"},
        {"id": "m3", "name": "COACH bag3", "price": 9000, "status": "ITEM_STATUS_SOLD_OUT"},
    ],
    "meta": {"nextPageToken": ""},
}


class TestMercariDpop:
    def test_generate_dpop_format(self):
        token = generate_dpop(method="POST", url="https://api.mercari.jp/v2/entities:search")
        parts = token.split(".")
        assert len(parts) == 3


class TestMercariSoldScraper:
    @patch("lib.resale.mercari_sold_scraper.requests.post")
    def test_fetch_median(self, mock_post: MagicMock):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = SAMPLE_RESPONSE
        mock_post.return_value = mock_resp

        result = fetch_mercari_sold_market("COACH バッグ")
        assert result.success is True
        assert result.price == 7000
        assert result.market_low == 5000
        assert result.market_high == 9000
        assert result.listing_samples == 3
        assert result.source == "mercari_sold"

    @patch("lib.resale.mercari_sold_scraper.requests.post")
    def test_fetch_empty(self, mock_post: MagicMock):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"items": [], "meta": {}}
        mock_post.return_value = mock_resp

        result = fetch_mercari_sold_market("存在しない商品xyz")
        assert result.success is False
        assert "見つかりません" in result.error

    @patch("lib.resale.mercari_sold_scraper.requests.post")
    def test_fetch_median_with_outlier_filter(self, mock_post: MagicMock):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "items": [
                {"id": "m1", "price": 5000},
                {"id": "m2", "price": 6000},
                {"id": "m3", "price": 7000},
                {"id": "m4", "price": 6500},
                {"id": "m5", "price": 6800},
                {"id": "m6", "price": 6900},
                {"id": "m7", "price": 500000},
            ],
            "meta": {"nextPageToken": ""},
        }
        mock_post.return_value = mock_resp

        result = fetch_mercari_sold_market("COACH バッグ")
        assert result.success is True
        assert result.price == 6650
        assert result.listing_samples == 6
        assert 500000 not in result.prices

    def test_empty_query(self):
        result = fetch_mercari_sold_market("   ")
        assert result.success is False


class TestMarketResearch:
    @patch("lib.resale.market_research.fetch_mercari_sold_market")
    def test_mercari_success(self, mock_mercari: MagicMock):
        from lib.resale.mercari_sold_scraper import MercariSoldMarket

        mock_mercari.return_value = MercariSoldMarket(
            success=True,
            price=8000,
            market_low=6000,
            market_high=10000,
            listing_samples=5,
        )
        result = fetch_resale_market("PRADA バッグ")
        assert result.success
        assert result.price == 8000
        assert result.source == "mercari_sold"

    @patch("lib.resale.market_research.fetch_mercari_sold_market")
    def test_mercari_failure_no_fallback(self, mock_mercari: MagicMock):
        from lib.resale.mercari_sold_scraper import MercariSoldMarket

        mock_mercari.return_value = MercariSoldMarket(success=False, error="API error")
        result = fetch_resale_market("COACH バッグ")
        assert not result.success
        assert result.error == "API error"
        assert result.price == 0
