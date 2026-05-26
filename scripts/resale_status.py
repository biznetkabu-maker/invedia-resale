"""Resale パイプライン状態表示。"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.console import setup_stdout  # noqa: E402

setup_stdout()

from config.settings import RESALE_SHEET_NAME  # noqa: E402
from lib.resale.channel_router import Channel, days_before_move  # noqa: E402
from lib.resale.circulation import evaluate_all  # noqa: E402
from lib.resale.inventory import RESALE_HEADER  # noqa: E402
from lib.resale.sheets import ensure_worksheet, worksheet_dataframe  # noqa: E402


def main() -> None:
    print(f"\n{'=' * 60}\n📊 Resale Pipeline Status\n{'=' * 60}")
    print(f"スプレッドシート: {RESALE_SHEET_NAME}")

    ensure_worksheet("Resale_Inventory", RESALE_HEADER)
    data = worksheet_dataframe("Resale_Inventory")
    if data.empty:
        print("❌ Resale_Inventory にデータがありません")
        return

    rows = data.to_dict("records")
    total = len(rows)

    status_counts = Counter(str(r.get("Status", "")).strip() for r in rows)
    channel_counts = Counter(str(r.get("Primary_Channel", "")).strip() for r in rows)
    class_counts = Counter(str(r.get("Classification", "")).strip() for r in rows)

    print(f"\n📦 在庫合計: {total} 件")
    print("\nステータス:")
    for k, v in status_counts.most_common():
        print(f"  {k or '(空)'}: {v}")

    print("\nチャネル:")
    for k, v in channel_counts.most_common():
        print(f"  {k or '(空)'}: {v}")

    print("\n分類:")
    for k, v in class_counts.most_common():
        print(f"  {k or '(空)'}: {v}")

    plans = evaluate_all(rows)
    print(f"\n🔄 循環待ち: {len(plans)} 件")
    for plan in plans[:10]:
        print(f"  - {plan.sku}: {plan.reason}")

    print("\n⏱️ 循環ルール:")
    for ch in Channel:
        print(f"  {ch.value}: {days_before_move(ch)} 日")

    pending = sum(1 for r in rows if str(r.get("Status", "")).strip().lower() == "pending")
    listed = sum(1 for r in rows if "listed" in str(r.get("Status", "")).lower())
    print(f"\n📤 出品待ち: {pending} | 出品中: {listed}")
    print("\n実行コマンド:")
    print("  python scripts/resale_research.py   … 相場自動取得")
    print("  python scripts/resale_intake.py     … 仕入れ → 利益判定")
    print("  python scripts/resale_list.py       … Go のみ自動出品")
    print("  python scripts/resale_circulate.py  … 30日ルール循環")

    if "Decision" in data.columns:
        dec = Counter(data["Decision"].astype(str))
        print("\n出品判定:")
        for k, v in dec.most_common():
            print(f"  {k}: {v}")

    if "Expected_Profit_JPY" in data.columns:
        go_rows = [r for r in rows if str(r.get("Decision", "")) == "Go"]
        if go_rows:
            profits = [int(float(str(r.get("Expected_Profit_JPY", "0")))) for r in go_rows]
            print(f"\n💰 Go 商品 期待利益: 合計 ¥{sum(profits):,} / 平均 ¥{sum(profits)//len(profits):,}")


if __name__ == "__main__":
    main()
