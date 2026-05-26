"""Resale: 売却ステータス同期（Resale_Sold + eBay orders）。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.console import setup_stdout  # noqa: E402

setup_stdout()

from lib.cli import parse_pipeline_args  # noqa: E402
from lib.logging_setup import setup_logging  # noqa: E402
from lib.notify import notify  # noqa: E402
from lib.resale.inventory import RESALE_HEADER  # noqa: E402
from lib.resale.sold_sync import SOLD_HEADER, mark_rows_sold, merge_sold_records, sync_ebay_sold  # noqa: E402
from lib.resale.sold_delist import delist_for_newly_sold_rows  # noqa: E402
from lib.resale.pipeline_exit import pipeline_exit  # noqa: E402
from lib.resale.sheets import ensure_worksheet, worksheet_dataframe, write_table  # noqa: E402

setup_logging("resale_sync_sold")


def main() -> None:
    args = parse_pipeline_args("Resale: Sync Sold")
    print(f"\n{'=' * 60}\n💰 Resale: 売却同期\n{'=' * 60}")

    ensure_worksheet("Resale_Inventory", RESALE_HEADER)
    ensure_worksheet("Resale_Sold", SOLD_HEADER)

    inv_df = worksheet_dataframe("Resale_Inventory")
    rows = inv_df.to_dict("records") if not inv_df.empty else []

    sold_df = worksheet_dataframe("Resale_Sold")
    sold_records = sold_df.to_dict("records") if not sold_df.empty else []

    ebay_sold = sync_ebay_sold(rows, dry_run=args.dry_run)
    if ebay_sold:
        print(f"eBay 注文: {len(ebay_sold)} 件")
        sold_records = merge_sold_records(sold_records, ebay_sold)

    updated_rows, count, newly_sold = mark_rows_sold(rows, sold_records)
    delist_msgs: list[str] = []
    if newly_sold:
        updated_rows, delist_msgs = delist_for_newly_sold_rows(
            updated_rows,
            sold_records,
            newly_sold,
            dry_run=args.dry_run,
        )
    print(f"売却反映: {count} 件")
    for msg in delist_msgs:
        print(f"  delist: {msg}")

    if args.dry_run:
        print("[dry-run] シート未更新")
        pipeline_exit()

    if count:
        write_table(
            "Resale_Inventory",
            RESALE_HEADER,
            [[r.get(c, "") for c in RESALE_HEADER] for r in updated_rows],
        )
    if ebay_sold:
        merged_sold = merge_sold_records(sold_df.to_dict("records") if not sold_df.empty else [], ebay_sold)
        write_table(
            "Resale_Sold",
            SOLD_HEADER,
            [[r.get(c, "") for c in SOLD_HEADER] for r in merged_sold],
        )
        notify("Resale Sold", f"{count} 件 sold / eBay 新規 {len(ebay_sold)} 件")
    elif count:
        notify("Resale Sold", f"{count} 件を sold に更新")
    if delist_msgs and not args.dry_run:
        notify("Resale Delist", "; ".join(delist_msgs[:8]))

    pipeline_exit()


if __name__ == "__main__":
    main()
