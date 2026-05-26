"""Resale: ウォッチリストキーワードの相場スキャン。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.console import setup_stdout  # noqa: E402

setup_stdout()

from lib.cli import parse_pipeline_args  # noqa: E402
from lib.logging_setup import setup_logging  # noqa: E402
from lib.notify import notify  # noqa: E402
from lib.resale.deal_scanner import DEAL_SCAN_HEADER, scan_watchlist, deal_candidates_to_rows  # noqa: E402
from lib.resale.sheets import ensure_worksheet, write_table  # noqa: E402

setup_logging("resale_scan_deals")


def main() -> None:
    args = parse_pipeline_args("Resale: Scan Deals")
    print(f"\n{'=' * 60}\n🔎 Resale: 仕入れ候補スキャン\n{'=' * 60}")

    results = scan_watchlist(dry_run=args.dry_run)
    if not results:
        print("config/resale_watchlist.json にキーワードを追加してください")
        return

    hot: list[str] = []
    for r in results:
        line = f"{r.keyword[:30]} | 相場¥{r.market_median:,} | 上限¥{r.max_buy:,} | n={r.listing_samples} | {r.note}"
        print(line)
        if r.max_buy > 0 and "余地" in r.note:
            hot.append(r.keyword)

    if hot and not args.dry_run:
        notify("Resale Scan", f"仕入れ余地 {len(hot)} 件: " + ", ".join(hot[:5]))

    if not args.dry_run:
        ensure_worksheet("Resale_Deal_Scan", DEAL_SCAN_HEADER)
        write_table("Resale_Deal_Scan", DEAL_SCAN_HEADER, deal_candidates_to_rows(results))
        print(f"\nResale_Deal_Scan に {len(results)} 行を保存しました")


if __name__ == "__main__":
    main()
