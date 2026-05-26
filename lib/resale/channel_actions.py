"""チャネル間移動時のアクション（eBay 出品停止など）。"""
from __future__ import annotations

import logging

from lib.resale.channel_router import Channel

logger = logging.getLogger("invedia")


def end_channel_listing(sku: str, channel: Channel, *, dry_run: bool = False) -> bool:
    if channel != Channel.EBAY:
        return False
    if dry_run:
        logger.info("[dry-run] eBay withdraw sku=%s", sku)
        return True
    try:
        from lib.ebay_client import EbayClient

        client = EbayClient()
        return client.withdraw_sku(sku)
    except Exception as exc:  # noqa: BLE001
        logger.warning("end_channel_listing failed sku=%s: %s", sku, exc)
        return False
