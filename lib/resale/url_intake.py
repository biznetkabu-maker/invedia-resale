"""仕入れ候補 URL からタイトル・価格ヒントを取得。"""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib import parse

import requests

from config.settings import REQUEST_TIMEOUT, SCRAPER_USER_AGENT


@dataclass(frozen=True)
class UrlIntakeResult:
    source_url: str
    title_jp: str
    price_hint: int
    platform: str
    ok: bool
    error: str = ""


def _detect_platform(url: str) -> str:
    host = parse.urlparse(url).netloc.lower()
    if "mercari" in host:
        return "mercari"
    if "yahoo" in host or "auctions.yahoo" in host:
        return "yahoo"
    if "rakuma" in host or "fril" in host:
        return "rakuma"
    return "unknown"


def _extract_meta(html: str) -> tuple[str, int]:
    title = ""
    price = 0

    og_title = re.search(r'property="og:title"\s+content="([^"]+)"', html)
    if og_title:
        title = og_title.group(1).strip()
    if not title:
        tag = re.search(r"<title>([^<]+)</title>", html, re.I)
        if tag:
            title = tag.group(1).split("|")[0].strip()

    for pat in (
        r'"price"\s*:\s*(\d+)',
        r'itemprop="price"\s+content="(\d+)"',
        r"¥\s*([0-9,]+)",
        r"([0-9,]+)\s*円",
    ):
        m = re.search(pat, html)
        if m:
            try:
                price = int(m.group(1).replace(",", ""))
                break
            except ValueError:
                continue
    return title, price


def fetch_from_url(url: str) -> UrlIntakeResult:
    url = url.strip()
    if not url.startswith("http"):
        return UrlIntakeResult(url, "", 0, "", False, "URL が不正です")

    platform = _detect_platform(url)
    headers = {"User-Agent": SCRAPER_USER_AGENT}
    try:
        resp = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
    except requests.RequestException as exc:
        return UrlIntakeResult(url, "", 0, platform, False, str(exc))

    title, price = _extract_meta(resp.text)
    if not title:
        return UrlIntakeResult(url, "", 0, platform, False, "タイトル取得失敗")
    return UrlIntakeResult(url, title, price, platform, True)
