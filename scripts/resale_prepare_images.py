"""Resale: 商品画像を出品用に準備。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.console import setup_stdout  # noqa: E402

setup_stdout()

from lib.cli import parse_pipeline_args  # noqa: E402
from lib.logging_setup import setup_logging  # noqa: E402
from lib.resale.image_prep import IMAGES_IN, prepare_sku_images  # noqa: E402
from lib.resale.inventory import INTAKE_HEADER, RESALE_HEADER  # noqa: E402
from lib.resale.sheets import ensure_worksheet, worksheet_dataframe, write_table  # noqa: E402

setup_logging("resale_prepare_images")


def main() -> None:
    args = parse_pipeline_args("Resale: Prepare Images")
    print(f"\n{'=' * 60}\n🖼 Resale: 画像準備\n{'=' * 60}")
    print(f"入力: {IMAGES_IN}")

    ensure_worksheet("Resale_Intake", INTAKE_HEADER)
    df = worksheet_dataframe("Resale_Intake")
    skus = [str(r.get("SKU", "")).strip() for r in df.to_dict("records")] if not df.empty else []
    if not skus and IMAGES_IN.is_dir():
        skus = [d.name for d in IMAGES_IN.iterdir() if d.is_dir()]

    total = 0
    url_updates: dict[str, str] = {}
    for sku in skus:
        if not sku:
            continue
        urls = prepare_sku_images(sku, dry_run=args.dry_run)
        if urls:
            url_updates[sku] = ",".join(urls)
            total += len(urls)
            print(f"  {sku}: {len(urls)} 枚")

    if args.dry_run or not url_updates:
        print(f"\n{'=' * 20}\n準備 {total} 枚")
        return

    inv = worksheet_dataframe("Resale_Inventory")
    if not inv.empty:
        rows = inv.to_dict("records")
        for row in rows:
            sku = str(row.get("SKU", "")).strip()
            if sku in url_updates:
                row["Image_URLs"] = url_updates[sku]
        write_table(
            "Resale_Inventory",
            RESALE_HEADER,
            [[r.get(c, "") for c in RESALE_HEADER] for r in rows],
        )
    print(f"\n✅ 画像準備 {total} 枚")


if __name__ == "__main__":
    main()
