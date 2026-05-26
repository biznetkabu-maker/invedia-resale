"""Resale Step 4: 在庫自動循環（30日ルール）。"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.console import setup_stdout  # noqa: E402

setup_stdout()

from lib.cli import parse_pipeline_args  # noqa: E402
from lib.logging_setup import setup_logging  # noqa: E402
from lib.notify import notify  # noqa: E402
from lib.resale.channel_actions import end_channel_listing  # noqa: E402
from lib.resale.circulation import CirculationAction, evaluate_all  # noqa: E402
from lib.resale.channel_router import Channel  # noqa: E402
from lib.resale.inventory import RESALE_HEADER, apply_circulation_update  # noqa: E402
from lib.resale.sheets import ensure_worksheet, worksheet_dataframe, write_table  # noqa: E402

setup_logging("resale_circulate")


def _parse_channel_from_row(row: dict) -> Channel | None:
    raw = str(row.get("Current_Channel", row.get("Primary_Channel", ""))).strip().lower()
    for ch in Channel:
        if ch.value == raw:
            return ch
    return None


def main() -> None:
    args = parse_pipeline_args("Resale Step 4: Inventory Circulation")
    print(f"\n{'=' * 60}\n🔄 Resale Step 4: 在庫自動循環（30日ルール）\n{'=' * 60}")
    if args.dry_run:
        print("  ※ dry-run: シートへ書き込みません")

    ensure_worksheet("Resale_Inventory", RESALE_HEADER)
    data = worksheet_dataframe("Resale_Inventory")
    if data.empty:
        print("❌ Resale_Inventory にデータがありません")
        return

    rows = data.to_dict("records")
    plans = evaluate_all(rows)

    if not plans:
        print("✅ 循環対象なし（全商品が閾値内）")
        return

    print(f"📋 循環プラン: {len(plans)} 件\n")
    for plan in plans:
        action_label = {
            CirculationAction.MOVE_CHANNEL: "チャネル移動",
            CirculationAction.DISCOUNT: "値下げ",
            CirculationAction.FINAL_MARKDOWN: "最終値下げ",
            CirculationAction.LIQUIDATE: "整理（損益分岐）",
            CirculationAction.BUNDLE: "セット販売",
        }.get(plan.action, plan.action.value)
        dest = plan.to_channel.value if plan.to_channel else "-"
        print(
            f"  {plan.sku}: {plan.from_channel.value} → {dest} "
            f"| {action_label} | ¥{plan.new_price_jpy:,} | {plan.days_listed}日 | {plan.reason}"
        )

    if args.dry_run:
        print(f"\n[dry-run] {len(plans)} 件の循環を実行予定")
        return

    plan_by_sku = {p.sku: p for p in plans}
    updated_rows: list[list] = []
    applied = 0
    for row in rows:
        sku = str(row.get("SKU", "")).strip()
        if sku in plan_by_sku:
            plan = plan_by_sku[sku]
            if plan.action == CirculationAction.MOVE_CHANNEL:
                from_ch = _parse_channel_from_row(row)
                if from_ch:
                    end_channel_listing(sku, from_ch, dry_run=args.dry_run)
            row = apply_circulation_update(row, plan)
            applied += 1
        updated_rows.append([row.get(col, "") for col in RESALE_HEADER])

    write_table("Resale_Inventory", RESALE_HEADER, updated_rows)
    print(f"\n✅ {applied} 件の循環を適用しました")
    if applied and not args.dry_run:
        notify("Resale Circulate", f"{applied} 件の在庫循環を適用")
    print("   次: python scripts/resale_list.py で再出品")


if __name__ == "__main__":
    main()
