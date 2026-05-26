"""Resale: 国内相場の自動取得（メルカリ売り切れ）。"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.console import setup_stdout  # noqa: E402

setup_stdout()

from lib.cli import parse_pipeline_args  # noqa: E402
from lib.logging_setup import setup_logging  # noqa: E402
from lib.resale.inventory import INTAKE_HEADER  # noqa: E402
from lib.resale.market_research import fetch_resale_market  # noqa: E402
from lib.resale.pipeline_exit import pipeline_exit  # noqa: E402
from lib.resale.sheets import ensure_worksheet, worksheet_dataframe, write_table  # noqa: E402

setup_logging("resale_research")


def main() -> None:
    args = parse_pipeline_args("Resale: Market Research")
    print(f"\n{'=' * 60}\n🔍 Resale: 国内相場リサーチ\n{'=' * 60}")

    ensure_worksheet("Resale_Intake", INTAKE_HEADER)
    df = worksheet_dataframe("Resale_Intake")
    if df.empty:
        print("⏭️ Resale_Intake が空のためスキップ")
        pipeline_exit()

    rows = df.to_dict("records")
    updated = 0
    skipped = 0
    errors = 0

    for row in rows:
        sku = str(row.get("SKU", "")).strip()
        title = str(row.get("Title_JP", "")).strip()
        brand = str(row.get("Brand_Hint", "")).strip()
        current_market = str(row.get("Market_Price_JPY", "")).strip()

        if current_market and current_market not in ("0", "nan"):
            skipped += 1
            continue
        if not title:
            print(f"⚠️ {sku or '?'}: タイトルなし")
            errors += 1
            continue

        query = f"{brand} {title}".strip() if brand else title
        if args.dry_run:
            print(f"[dry-run] 相場取得: {query[:40]}")
            updated += 1
            continue

        result = fetch_resale_market(query)
        if not result.success:
            print(f"❌ {sku}: {result.error or '取得失敗'}")
            errors += 1
            continue

        price = result.price
        if price <= 0:
            print(f"❌ {sku}: 価格不正")
            errors += 1
            continue

        row["Market_Price_JPY"] = str(price)
        row["Listing_Samples"] = str(result.listing_samples)
        row["Market_Low"] = str(result.market_low or price)
        row["Market_High"] = str(result.market_high or price)
        updated += 1
        print(
            f"✅ {sku}: ¥{price:,} ({result.source}) "
            f"samples={row['Listing_Samples']}"
        )
        time.sleep(0.8)

    if args.dry_run:
        print(f"\n[dry-run] 相場更新予定: {updated} 件 / スキップ {skipped} 件")
        pipeline_exit()

    if updated > 0:
        header = list(df.columns)
        sheet_rows = [[row.get(h, "") for h in header] for row in rows]
        write_table("Resale_Intake", header, sheet_rows)
        print(f"\n✅ 相場更新 {updated} 件 → Resale_Intake")
    else:
        print(f"\n⏭️ 更新なし（スキップ {skipped} 件）")

    print("   次: python scripts/resale_intake.py")
    pipeline_exit(errors=errors)


if __name__ == "__main__":
    main()
