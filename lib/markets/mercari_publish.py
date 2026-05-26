"""メルカリ出品（Playwright / CSV フォールバック）。"""
from __future__ import annotations

import os
from pathlib import Path

from lib.markets.mercari import MercariListingDraft, export_csv

AUTH_DIR = Path(__file__).resolve().parent.parent.parent / "config" / "browser_auth"


def _browser_enabled() -> bool:
    return os.environ.get("MERCARI_LIST_MODE", "csv").strip().lower() == "browser"


def publish_drafts(drafts: list[MercariListingDraft], output_path: Path, *, dry_run: bool) -> dict[str, dict]:
    if dry_run or not _browser_enabled():
        if not dry_run:
            export_csv(drafts, output_path)
        return {d.sku: {"mode": "csv", "path": str(output_path)} for d in drafts}

    try:
        from lib.resale.browser_listing import publish_mercari_batch
    except ImportError:
        export_csv(drafts, output_path)
        return {d.sku: {"mode": "csv", "path": str(output_path)} for d in drafts}

    return publish_mercari_batch(drafts, dry_run=dry_run)
