"""Resale 専用スプレッドシートの接続・必須タブ確認。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.console import setup_stdout  # noqa: E402

setup_stdout()

from config.settings import RESALE_SHEET_NAME, get_service_account_info  # noqa: E402
from lib.resale.deal_scanner import DEAL_SCAN_HEADER  # noqa: E402
from lib.resale.inventory import INTAKE_HEADER, RESALE_HEADER  # noqa: E402
from lib.resale.sheets import ensure_worksheet, get_workbook  # noqa: E402
from lib.resale.sold_sync import SOLD_HEADER  # noqa: E402
from lib.sheets import list_spreadsheet_titles  # noqa: E402

REQUIRED = (
    ("Resale_Intake", INTAKE_HEADER),
    ("Resale_Inventory", RESALE_HEADER),
    ("Resale_Sold", SOLD_HEADER),
    ("Resale_Deal_Scan", DEAL_SCAN_HEADER),
)


def main() -> None:
    print(f"\n=== Resale 稼働確認 ===\n対象: {RESALE_SHEET_NAME}\n")
    errors: list[str] = []

    try:
        get_service_account_info()
        print("✓ Google 認証")
    except RuntimeError as exc:
        errors.append(str(exc))

    titles = list_spreadsheet_titles()
    if RESALE_SHEET_NAME not in titles:
        errors.append(f"'{RESALE_SHEET_NAME}' が共有されていません（編集者で共有してください）")
    else:
        print("✓ スプレッドシート共有")

    try:
        wb = get_workbook()
        existing = {ws.title for ws in wb.worksheets()}
        for name, header in REQUIRED:
            if name not in existing:
                ensure_worksheet(name, header)
                print(f"✓ タブ作成: {name}")
            else:
                print(f"✓ タブ確認: {name}")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"ワークブック接続失敗: {exc}")

    if errors:
        print("\n❌ エラー:")
        for err in errors:
            print(f"  - {err}")
        sys.exit(1)

    print("\n✅ Resale スプレッドシート OK")


if __name__ == "__main__":
    main()
