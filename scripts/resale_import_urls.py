"""Resale: Source_URL から Intake 行を自動補完。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.console import setup_stdout  # noqa: E402

setup_stdout()

from lib.cli import parse_pipeline_args  # noqa: E402
from lib.logging_setup import setup_logging  # noqa: E402
from lib.resale.inventory import INTAKE_HEADER  # noqa: E402
from lib.resale.pipeline_exit import pipeline_exit  # noqa: E402
from lib.resale.url_intake import fetch_from_url  # noqa: E402
from lib.resale.sheets import ensure_worksheet, worksheet_dataframe, write_table  # noqa: E402

setup_logging("resale_import_urls")


def main() -> None:
    args = parse_pipeline_args("Resale: Import URLs")
    print(f"\n{'=' * 60}\n🔗 Resale: URL 取込\n{'=' * 60}")

    ensure_worksheet("Resale_Intake", INTAKE_HEADER)
    df = worksheet_dataframe("Resale_Intake")
    if df.empty:
        print("⏭️ Resale_Intake が空のためスキップ")
        pipeline_exit()

    rows = df.to_dict("records")
    updated = 0
    errors = 0
    for row in rows:
        url = str(row.get("Source_URL", "")).strip()
        if not url:
            continue
        if str(row.get("Title_JP", "")).strip() and not args.dry_run:
            continue

        if args.dry_run:
            print(f"[dry-run] fetch {url[:60]}")
            updated += 1
            continue

        result = fetch_from_url(url)
        if not result.ok:
            print(f"❌ {url[:40]}: {result.error}")
            errors += 1
            continue
        row["Title_JP"] = result.title_jp
        row["Source_URL"] = result.source_url
        if result.price_hint and not str(row.get("Market_Price_JPY", "")).strip():
            row["Market_Price_JPY"] = str(result.price_hint)
        updated += 1
        print(f"✅ {result.title_jp[:40]} ¥{result.price_hint:,}")

    if args.dry_run:
        print(f"\n[dry-run] 更新予定 {updated} 件")
        pipeline_exit()

    if updated:
        header = list(df.columns) if len(df.columns) >= len(INTAKE_HEADER) else INTAKE_HEADER
        for h in INTAKE_HEADER:
            if h not in header:
                header.append(h)
        write_table("Resale_Intake", header, [[row.get(h, "") for h in header] for row in rows])
    print(f"\n✅ URL 取込 {updated} 件")
    pipeline_exit(errors=errors)


if __name__ == "__main__":
    main()
