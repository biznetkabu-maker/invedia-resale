"""Resale Step 0: 仕入れ後の自動分類 → Resale_Inventory 同期。"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.console import setup_stdout  # noqa: E402

setup_stdout()

from lib.cli import parse_pipeline_args  # noqa: E402
from lib.logging_setup import setup_logging  # noqa: E402
from lib.resale.inventory import INTAKE_HEADER, RESALE_HEADER, sync_resale_inventory  # noqa: E402
from lib.resale.pipeline_exit import pipeline_exit  # noqa: E402
from lib.resale.sheets import ensure_worksheet, worksheet_dataframe  # noqa: E402

setup_logging("resale_intake")


def main() -> None:
    args = parse_pipeline_args("Resale Step 0: Intake & Classify")
    print(f"\n{'=' * 60}\n📦 Resale Step 0: 仕入れ → 自動分類\n{'=' * 60}")
    if args.dry_run:
        print("  ※ dry-run: シートへ書き込みません")

    ensure_worksheet("Resale_Intake", INTAKE_HEADER)
    ensure_worksheet("Resale_Inventory", RESALE_HEADER)

    intake_df = worksheet_dataframe("Resale_Intake")
    if intake_df.empty:
        print("⏭️ Resale_Intake が空のためスキップ")
        pipeline_exit()

    existing_df = worksheet_dataframe("Resale_Inventory")
    intake_rows = intake_df.to_dict("records")
    existing_rows = existing_df.to_dict("records") if not existing_df.empty else []

    count = sync_resale_inventory(intake_rows, existing_rows, dry_run=args.dry_run)

    if not args.dry_run and count > 0:
        inv_df = worksheet_dataframe("Resale_Inventory")
        if "Classification" in inv_df.columns:
            cls_counts = Counter(inv_df["Classification"].astype(str))
            ch_counts = Counter(inv_df["Primary_Channel"].astype(str))
            dec_counts = Counter(inv_df["Decision"].astype(str)) if "Decision" in inv_df.columns else Counter()
            print("\n📊 分類内訳:")
            for k, v in cls_counts.most_common():
                print(f"   {k}: {v} 件")
            print("\n📊 チャネル内訳:")
            for k, v in ch_counts.most_common():
                print(f"   {k}: {v} 件")
            if dec_counts:
                print("\n📊 出品判定:")
                for k, v in dec_counts.most_common():
                    print(f"   {k}: {v} 件")

    print(f"\n✅ 完了: Resale_Inventory {count} 件")
    pipeline_exit()


if __name__ == "__main__":
    main()
