"""Image_URLs 列のパース。"""
from __future__ import annotations

from typing import Any


def parse_image_urls(value: Any) -> tuple[str, ...]:
    raw = str(value or "").strip()
    if not raw:
        return ()
    urls: list[str] = []
    for part in raw.split(","):
        url = part.strip()
        if url.startswith("http://") or url.startswith("https://"):
            urls.append(url)
    return tuple(urls)


def primary_image_url(value: Any) -> str:
    urls = parse_image_urls(value)
    return urls[0] if urls else ""
