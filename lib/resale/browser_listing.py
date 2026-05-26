"""Playwright によるメルカリ/ラクマ出品（要ログインセッション）。"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

AUTH_DIR = Path(__file__).resolve().parent.parent.parent / "config" / "browser_auth"
MERCARI_SELL_URL = os.environ.get("MERCARI_SELL_URL", "https://jp.mercari.com/sell")
RAKUMA_SELL_URL = os.environ.get("RAKUMA_SELL_URL", "https://fril.jp/item/new")


def _auth_state(platform: str) -> Path:
    AUTH_DIR.mkdir(parents=True, exist_ok=True)
    return AUTH_DIR / f"{platform}_storage.json"


def save_login_session(platform: str) -> None:
    """初回: python scripts/resale_browser_login.py --platform mercari"""
    from playwright.sync_api import sync_playwright

    url = MERCARI_SELL_URL if platform == "mercari" else RAKUMA_SELL_URL
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.goto(url)
        print(f"{platform}: ログイン後 Enter を押してください")
        input()
        context.storage_state(path=str(_auth_state(platform)))
        browser.close()


def _fill_and_submit(page: Any, draft: Any, *, platform: str) -> None:
    """PF UI 変更に弱いが、最小項目を自動入力。"""
    title_sel = os.environ.get(f"{platform.upper()}_SEL_TITLE", 'input[name="name"], input[placeholder*="商品名"]')
    price_sel = os.environ.get(f"{platform.upper()}_SEL_PRICE", 'input[name="price"], input[placeholder*="価格"]')
    desc_sel = os.environ.get(f"{platform.upper()}_SEL_DESC", 'textarea[name="description"], textarea')

    page.fill(title_sel, draft.title[:40])
    page.fill(price_sel, str(draft.price_jpy))
    page.fill(desc_sel, draft.description[:1000])
    images = getattr(draft, "image_urls", ()) or ()
    if images:
        print(f"  ℹ️ {getattr(draft, 'sku', '?')}: 画像 {len(images)} 枚（Browser 自動アップロードは未対応・手動追加）")
    submit_sel = os.environ.get(f"{platform.upper()}_SEL_SUBMIT", 'button[type="submit"]')
    if os.environ.get(f"{platform.upper()}_AUTO_SUBMIT", "0") == "1":
        page.click(submit_sel)


def publish_mercari_batch(drafts: list[Any], *, dry_run: bool = False) -> dict[str, dict]:
    from playwright.sync_api import sync_playwright

    state = _auth_state("mercari")
    if not state.exists():
        raise RuntimeError("Mercari セッションなし: python scripts/resale_browser_login.py --platform mercari")

    results: dict[str, dict] = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=os.environ.get("BROWSER_HEADLESS", "1") != "0")
        context = browser.new_context(storage_state=str(state))
        page = context.new_page()
        for draft in drafts:
            if dry_run:
                results[draft.sku] = {"mode": "browser", "status": "dry-run"}
                continue
            page.goto(MERCARI_SELL_URL)
            _fill_and_submit(page, draft, platform="mercari")
            results[draft.sku] = {"mode": "browser", "status": "submitted"}
        browser.close()
    return results


def publish_rakuma_batch(drafts: list[Any], *, dry_run: bool = False) -> dict[str, dict]:
    from playwright.sync_api import sync_playwright

    state = _auth_state("rakuma")
    if not state.exists():
        raise RuntimeError("Rakuma セッションなし: python scripts/resale_browser_login.py --platform rakuma")

    results: dict[str, dict] = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=os.environ.get("BROWSER_HEADLESS", "1") != "0")
        context = browser.new_context(storage_state=str(state))
        page = context.new_page()
        for draft in drafts:
            if dry_run:
                results[draft.sku] = {"mode": "browser", "status": "dry-run"}
                continue
            page.goto(RAKUMA_SELL_URL)
            _fill_and_submit(page, draft, platform="rakuma")
            results[draft.sku] = {"mode": "browser", "status": "submitted"}
        browser.close()
    return results
