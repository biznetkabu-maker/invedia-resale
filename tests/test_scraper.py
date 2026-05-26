from pathlib import Path

from lib.scraper import _parse_listing, is_valid_jan
from lib.scraper_config import load_scraper_config, reload_scraper_config

FIXTURE = Path(__file__).parent / "fixtures" / "rakuten_sample.html"


def test_valid_jan():
    assert is_valid_jan("4901680185192") is True


def test_parse_listing_with_config():
    reload_scraper_config()
    cfg = load_scraper_config()
    rakuten = next(s for s in cfg.sources if s.name == "Rakuten")
    html = FIXTURE.read_text(encoding="utf-8")
    result = _parse_listing(html, "https://example.test/", rakuten, cfg)
    assert result.success
    assert result.data["jan"] == "4901680185192"
    assert result.data["price"] == 1980
    assert result.data["weight"] == 200


def test_config_has_sources():
    cfg = load_scraper_config()
    names = {s.name for s in cfg.sources}
    assert "Yahoo" in names
    assert "Rakuten" in names
