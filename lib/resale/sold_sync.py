"""売却（sold）ステータス同期。"""
from __future__ import annotations

import logging
from datetime import date
from typing import Any

from lib.resale.channel_router import Channel

logger = logging.getLogger("invedia")

SOLD_HEADER = ["SKU", "Sold_Channel", "Sold_Price_JPY", "Sold_At", "Notes"]


def mark_rows_sold(
    rows: list[dict[str, Any]],
    sold_records: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int, set[str]]:
    sold_map = {str(r.get("SKU", "")).strip(): r for r in sold_records if str(r.get("SKU", "")).strip()}
    updated = 0
    newly_sold: set[str] = set()
    result: list[dict[str, Any]] = []
    for row in rows:
        row = dict(row)
        sku = str(row.get("SKU", "")).strip()
        if sku in sold_map:
            rec = sold_map[sku]
            if str(row.get("Status", "")).strip().lower() == "sold":
                result.append(row)
                continue
            row["Status"] = "sold"
            row["Current_Channel"] = str(rec.get("Sold_Channel", row.get("Current_Channel", "")))
            sold_at = str(rec.get("Sold_At", date.today().isoformat())).strip()[:10]
            row["Sold_At"] = sold_at
            note = str(rec.get("Notes", "")).strip()
            if note:
                existing = str(row.get("Notes", "")).strip()
                row["Notes"] = "; ".join(p for p in (existing, note) if p)
            updated += 1
            newly_sold.add(sku)
        result.append(row)
    return result, updated, newly_sold


def sync_ebay_sold(
    rows: list[dict[str, Any]],
    *,
    dry_run: bool = False,
) -> list[dict[str, str]]:
    if dry_run:
        return []

    already_sold = {
        str(r.get("SKU", "")).strip()
        for r in rows
        if str(r.get("SKU", "")).strip() and str(r.get("Status", "")).strip().lower() == "sold"
    }

    try:
        from lib.ebay_client import EbayClient

        client = EbayClient()
        orders = client.get_recent_orders(limit=50)
    except Exception as exc:
        logger.warning("eBay sold sync failed: %s", exc)
        return []

    sold: list[dict[str, str]] = []
    seen: set[str] = set()
    for order in orders:
        for item in order.get("lineItems", []):
            sku = str(item.get("sku", "")).strip()
            if not sku or sku in already_sold or sku in seen:
                continue
            seen.add(sku)
            sold.append(
                {
                    "SKU": sku,
                    "Sold_Channel": Channel.EBAY.value,
                    "Sold_Price_JPY": "",
                    "Sold_At": str(order.get("creationDate", ""))[:10],
                    "Notes": "eBay order sync",
                }
            )
    return sold


def merge_sold_records(
    existing: list[dict[str, Any]],
    new_records: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Resale_Sold シート用 — 既存 SKU は上書きしない。"""
    by_sku = {str(r.get("SKU", "")).strip(): r for r in existing if str(r.get("SKU", "")).strip()}
    for rec in new_records:
        sku = str(rec.get("SKU", "")).strip()
        if sku and sku not in by_sku:
            by_sku[sku] = rec
    return [by_sku[k] for k in sorted(by_sku)]
