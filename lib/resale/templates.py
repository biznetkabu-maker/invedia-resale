"""チャネル別タイトル・説明文テンプレート（Step 3）。"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any

from config.settings import RESALE_RULES_PATH
from lib.resale.channel_router import Channel


@lru_cache(maxsize=1)
def _load_rules() -> dict[str, Any]:
    if not RESALE_RULES_PATH.exists():
        return {}
    data = json.loads(RESALE_RULES_PATH.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _templates() -> dict[str, str]:
    return _load_rules().get("templates", {})


def _clean_title(title: str) -> str:
    temp = re.sub(r"[【】［］（）()\[\]!！？?]", " ", str(title))
    return " ".join(temp.split())


def build_title(
    title_jp: str,
    brand: str,
    channel: Channel,
    *,
    title_en: str = "",
) -> str:
    """チャネル別タイトル生成。"""
    base = _clean_title(title_jp)
    if brand and brand.upper() not in base.upper():
        base = f"{brand} {base}"

    if channel == Channel.EBAY:
        tpl = _templates()
        en = title_en.strip() or base
        suffix = tpl.get("ebay_title_suffix", " | Authentic from Japan")
        result = f"{en}{suffix}"
        return result[:80]

    if channel == Channel.RAKUMA:
        return f"【ラクマ限定】{base}"[:40]

    return base[:40]


def build_description(
    title_jp: str,
    brand: str,
    condition: str,
    channel: Channel,
    *,
    title_en: str = "",
    extra: str = "",
) -> str:
    """チャネル別説明文生成。"""
    tpl = _templates()
    lines: list[str] = []

    if channel == Channel.EBAY:
        lines.append(title_en.strip() or title_jp)
        if brand:
            lines.append(f"Brand: {brand}")
        lines.append(f"Condition: {condition}")
        if extra.strip():
            lines.append(extra.strip())
        lines.append(tpl.get("ebay_description_footer", "Shipped from Japan."))
        return "\n".join(lines)

    lines.append(_clean_title(title_jp))
    if brand:
        lines.append(f"ブランド: {brand}")
    lines.append(f"状態: {condition}")
    if extra.strip():
        lines.append(extra.strip())

    footer_key = "mercari_description_footer" if channel == Channel.MERCARI else "rakuma_description_footer"
    lines.append(tpl.get(footer_key, "即購入OK"))
    return "\n".join(lines)


def clear_templates_cache() -> None:
    _load_rules.cache_clear()
