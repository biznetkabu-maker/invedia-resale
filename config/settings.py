"""Invedia パイプライン共通設定。"""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CREDENTIALS_PATH = ROOT / "config" / "credentials.json"
OUTPUT_DIR = ROOT / "output_csv"
LOG_DIR = ROOT / "logs"
DOWNLOADS_DIR = Path(os.environ.get("USERPROFILE", "~")) / "Downloads"
EXCLUDE_RULES_PATH = ROOT / "config" / "exclude_rules.json"
CATEGORY_MAP_PATH = ROOT / "config" / "category_map.json"
EBAY_CATEGORY_MAP_PATH = ROOT / "config" / "ebay_category_map.json"
EBAY_TOKENS_PATH = ROOT / "config" / "ebay_tokens.json"
SCRAPER_SELECTORS_PATH = ROOT / "config" / "scraper_selectors.json"
AMAZON_PRICES_PATH = ROOT / "config" / "amazon_prices.csv"
CHANNEL_GATES_PATH = ROOT / "config" / "channel_gates.json"
RESALE_RULES_PATH = ROOT / "config" / "resale_rules.json"
INTAKE_FILTERS_PATH = ROOT / "config" / "intake_filters.json"
SHOPEE_SCRAPE_SELECTORS_PATH = ROOT / "config" / "shopee_scrape_selectors.json"
DEEPL_CACHE_PATH = ROOT / "data" / "deepl_cache.json"

_env_file = ROOT / ".env"
if _env_file.exists():
    for line in _env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def _load_sheet_name_from(*, env_key: str, file_path: Path, default: str) -> str:
    env_name = os.environ.get(env_key, "").strip()
    if env_name:
        return env_name
    if file_path.exists():
        name = file_path.read_text(encoding="utf-8").strip()
        if name:
            return name
    return default


def _load_sheet_name() -> str:
    return _load_sheet_name_from(
        env_key="INVIDIA_SHEET_NAME",
        file_path=ROOT / "config" / "sheet_name.txt",
        default="Invedia.system",
    )


def _load_resale_sheet_name() -> str:
    dedicated = _load_sheet_name_from(
        env_key="INVIDIA_RESALE_SHEET_NAME",
        file_path=ROOT / "config" / "resale_sheet_name.txt",
        default="",
    )
    if dedicated:
        return dedicated
    return _load_sheet_name()


SHEET_NAME = _load_sheet_name()
RESALE_SHEET_NAME = _load_resale_sheet_name()
DEEPL_BATCH_SIZE = int(os.environ.get("DEEPL_BATCH_SIZE", "40"))
P2_REQUEST_DELAY = float(os.environ.get("P2_REQUEST_DELAY", "0.8"))
P2_CONCURRENCY = int(os.environ.get("P2_CONCURRENCY", "4"))
P2_RETRY_DELAY = float(os.environ.get("P2_RETRY_DELAY", "1.5"))
REQUEST_TIMEOUT = int(os.environ.get("REQUEST_TIMEOUT", "10"))
LISTING_MIN_MARGIN = float(os.environ.get("LISTING_MIN_MARGIN", "15"))
DEFAULT_CATEGORY_ID = os.environ.get("DEFAULT_CATEGORY_ID", "11027421").strip()
DEEPL_CACHE_ENABLED = os.environ.get("DEEPL_CACHE_ENABLED", "1").strip() not in (
    "0",
    "false",
    "False",
)
SHEET_WRITE_CHUNK = int(os.environ.get("SHEET_WRITE_CHUNK", "500"))
CLEAR_SOURCING = os.environ.get("CLEAR_SOURCING", "1").strip() not in ("0", "false", "False")
RETRY_FAILED_RESEARCH = os.environ.get("RETRY_FAILED_RESEARCH", "1").strip() not in (
    "0",
    "false",
    "False",
)
AUTO_PARTIAL_STEP3 = os.environ.get("AUTO_PARTIAL_STEP3", "1").strip() not in (
    "0",
    "false",
    "False",
)
SCRAPER_USER_AGENT = os.environ.get(
    "SCRAPER_USER_AGENT",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
)

EBAY_CLIENT_ID = os.environ.get("EBAY_CLIENT_ID", "").strip()
EBAY_CLIENT_SECRET = os.environ.get("EBAY_CLIENT_SECRET", "").strip()
EBAY_RUNAME = os.environ.get("EBAY_RUNAME", "").strip()
EBAY_SANDBOX = os.environ.get("EBAY_SANDBOX", "1").strip() not in ("0", "false", "False")
EBAY_MARKETPLACE_ID = os.environ.get("EBAY_MARKETPLACE_ID", "EBAY_US").strip()
EBAY_MARKETPLACE_CURRENCY = os.environ.get("EBAY_MARKETPLACE_CURRENCY", "USD").strip()
EBAY_MERCHANT_LOCATION_KEY = os.environ.get("EBAY_MERCHANT_LOCATION_KEY", "default").strip()
EBAY_DEFAULT_CATEGORY_ID = os.environ.get("EBAY_DEFAULT_CATEGORY_ID", "11854").strip()
EBAY_DEFAULT_IMAGE_URL = os.environ.get("EBAY_DEFAULT_IMAGE_URL", "").strip()
EBAY_PAYMENT_POLICY_ID = os.environ.get("EBAY_PAYMENT_POLICY_ID", "").strip()
EBAY_RETURN_POLICY_ID = os.environ.get("EBAY_RETURN_POLICY_ID", "").strip()
EBAY_FULFILLMENT_POLICY_ID = os.environ.get("EBAY_FULFILLMENT_POLICY_ID", "").strip()
EBAY_SGD_TO_USD = float(os.environ.get("EBAY_SGD_TO_USD", "0.74"))
EBAY_DEFAULT_QUANTITY = int(os.environ.get("EBAY_DEFAULT_QUANTITY", "20"))
EBAY_LOCATION_COUNTRY = os.environ.get("EBAY_LOCATION_COUNTRY", "JP").strip()
EBAY_LOCATION_CITY = os.environ.get("EBAY_LOCATION_CITY", "Tokyo").strip()

LAUNCH_MODE = os.environ.get("LAUNCH_MODE", "0").strip() not in ("0", "false", "False")
PROCUREMENT_MIN_JIT_SCORE = int(os.environ.get("PROCUREMENT_MIN_JIT_SCORE", "60"))
PROCUREMENT_MIN_PO_SCORE = int(os.environ.get("PROCUREMENT_MIN_PO_SCORE", "40"))
STOCK_SKU_COUNT = int(os.environ.get("STOCK_SKU_COUNT", "5"))
PROCUREMENT_PRICE_MODE = os.environ.get("PROCUREMENT_PRICE_MODE", "min").strip().lower()

_active_raw = os.environ.get("ACTIVE_CHANNELS", "shopee_sg").strip()
ACTIVE_CHANNELS = tuple(
    ch.strip() for ch in _active_raw.split(",") if ch.strip()
) or ("shopee_sg",)

MY_CONFIG_KEYS = ("FX_MY", "Fee_MY", "MinProfit_MY")

REQUIRED_CONFIG_KEYS = (
    "FX_SG",
    "Fee_SG",
    "MinProfit_SG",
    "OpenLogi_Outbound",
    "OpenLogi_Material",
)


def get_deepl_auth_key() -> str:
    key = os.environ.get("DEEPL_AUTH_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "DEEPL_AUTH_KEY が未設定です。.env に DEEPL_AUTH_KEY=... を追加してください。"
        )
    return key


def get_service_account_info() -> dict:
    """認証: credentials.json 優先、なければ .env の JSON。"""
    if CREDENTIALS_PATH.exists():
        return json.loads(CREDENTIALS_PATH.read_text(encoding="utf-8"))

    raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    if raw:
        return json.loads(raw)

    raise RuntimeError(
        "Google 認証がありません。config/credentials.json を置くか、"
        ".env に GOOGLE_SERVICE_ACCOUNT_JSON を設定してください。"
    )
