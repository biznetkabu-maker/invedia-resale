from lib.scraper import is_valid_jan
from lib.sku import clean_product_title, extract_3letter_code


def test_clean_title():
    assert "在庫あり" not in clean_product_title("テスト商品 在庫あり 日本直送")


def test_extract_code():
    assert len(extract_3letter_code("SONY Camera")) == 3


def test_jan_valid():
    assert is_valid_jan("4901680185192") is True
    assert is_valid_jan("1234567890123") is False
