"""売却時の他チャネル delist（eBay API + 国内 PF 手動フラグ）。"""
from __future__ import annotations

import logging
from typing import Any

from lib.resale.channel_router import Channel

logger = logging.getLogger("invedia")


def _append_note(row: dict[str, Any], note: str) -> None:
    existing = str(row.get("Notes", "")).strip()
    if note in existing:
        return
    row["Notes"] = "; ".join(p for p in (existing, note) if p)


def _channel_was_live(row: dict[str, Any], channel: Channel) -> bool:
    status = str(row.get("Status", "")).strip().lower()
    current = str(row.get("Current_Channel", "")).strip().lower()
    if channel == Channel.EBAY:
        return bool(str(row.get("Ebay_Listing_ID", "")).strip()) or status == "listed_ebay"
    if channel == Channel.MERCARI:
        return status in ("listed_mercari", "csv_exported_mercari") or (
            current == "mercari" and status.startswith("listed")
        )
    if channel == Channel.RAKUMA:
        return status in ("listed_rakuma", "csv_exported_rakuma") or (
            current == "rakuma" and status.startswith("listed")
        )
    return False


def delist_other_channels(
    row: dict[str, Any],
    sold_channel: str,
    *,
    dry_run: bool = False,
) -> tuple[dict[str, Any], list[str]]:
    """
    売却チャネル以外の出品を停止。

    - eBay: withdraw API
    - メルカリ/ラクマ: 手動 delist フラグを Notes に追記
    """
    row = dict(row)
    sku = str(row.get("SKU", "")).strip()
    if not sku:
        return row, []

    try:
        sold_ch = Channel(str(sold_channel).strip().lower())
    except ValueError:
        sold_ch = None

    messages: list[str] = []
    for ch in Channel:
        if sold_ch and ch == sold_ch:
            continue
        if not _channel_was_live(row, ch):
            continue

        if ch == Channel.EBAY:
            from lib.resale.channel_actions import end_channel_listing

            ok = end_channel_listing(sku, ch, dry_run=dry_run)
            if ok:
                row["Ebay_Listing_ID"] = ""
                msg = f"eBay delist OK ({sku})"
                messages.append(msg)
                logger.info(msg)
            else:
                _append_note(row, "要delist: eBay")
                messages.append(f"eBay delist 失敗 ({sku})")
        elif ch == Channel.MERCARI:
            _append_note(row, "要delist: メルカリ（売却済み）")
            messages.append(f"要delist: メルカリ ({sku})")
        elif ch == Channel.RAKUMA:
            _append_note(row, "要delist: ラクマ（売却済み）")
            messages.append(f"要delist: ラクマ ({sku})")

    return row, messages


def delist_for_newly_sold_rows(
    rows: list[dict[str, Any]],
    sold_records: list[dict[str, Any]],
    newly_sold_skus: set[str],
    *,
    dry_run: bool = False,
) -> tuple[list[dict[str, Any]], list[str]]:
    sold_map = {str(r.get("SKU", "")).strip(): r for r in sold_records if str(r.get("SKU", "")).strip()}
    all_messages: list[str] = []
    result: list[dict[str, Any]] = []

    for row in rows:
        row = dict(row)
        sku = str(row.get("SKU", "")).strip()
        if sku in newly_sold_skus and sku in sold_map:
            sold_ch = str(sold_map[sku].get("Sold_Channel", "")).strip()
            row, msgs = delist_other_channels(row, sold_ch, dry_run=dry_run)
            all_messages.extend(msgs)
        result.append(row)

    return result, all_messages
