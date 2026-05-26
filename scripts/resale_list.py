"""Resale Step 1-3: チャネル別自動出品（eBay API / メルカリCSV / ラクマCSV）。"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.console import setup_stdout  # noqa: E402

setup_stdout()

from config.settings import EBAY_SANDBOX, OUTPUT_DIR  # noqa: E402
from lib.cli import add_pipeline_args  # noqa: E402
from lib.ebay_client import EbayClient, validate_listing_policies  # noqa: E402
from lib.logging_setup import setup_logging  # noqa: E402
from lib.markets.mercari import row_to_draft as mercari_draft  # noqa: E402
from lib.markets.mercari_publish import publish_drafts as publish_mercari  # noqa: E402
from lib.markets.rakuma import row_to_draft as rakuma_draft  # noqa: E402
from lib.markets.rakuma_publish import publish_drafts as publish_rakuma  # noqa: E402
from lib.markets.resale_ebay import ResaleEbayDraft, row_to_draft as ebay_draft  # noqa: E402
from lib.notify import notify  # noqa: E402
from lib.resale.channel_router import Channel  # noqa: E402
from lib.resale.inventory import (  # noqa: E402
    RESALE_HEADER,
    apply_listed_status_updates,
    filter_pending_rows,
)
from lib.resale.pipeline_exit import pipeline_exit  # noqa: E402
from lib.resale.sheets import ensure_worksheet, worksheet_dataframe, write_table  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Resale: Auto List (eBay / Mercari / Rakuma)")
    add_pipeline_args(parser)
    parser.add_argument(
        "--channel",
        choices=["ebay", "mercari", "rakuma", "all"],
        default="all",
        help="出品チャネル (default: all)",
    )
    return parser.parse_args()


def _publish_ebay(client: EbayClient, draft: ResaleEbayDraft) -> dict:
    client.upsert_inventory_item(
        sku=draft.sku,
        title=draft.title,
        description=draft.description,
        image_urls=draft.image_urls,
        quantity=draft.quantity,
        condition=draft.condition,
    )
    offers = client.get_offers_for_sku(draft.sku)
    offer_id = str(offers[0].get("offerId", "")).strip() if offers else ""
    if not offer_id:
        offer_id = client.create_offer(
            sku=draft.sku,
            category_id=draft.category_id,
            price_value=draft.price_value,
            currency=draft.currency,
            description=draft.description,
            quantity=draft.quantity,
        )
    published = client.publish_offer(offer_id)
    return {"offer_id": offer_id, "listing_id": str(published.get("listingId", "")).strip()}


def _write_inventory_rows(rows: list[dict]) -> None:
    sheet_rows = [[row.get(col, "") for col in RESALE_HEADER] for row in rows]
    write_table("Resale_Inventory", RESALE_HEADER, sheet_rows)


def _list_ebay(rows: list[dict], *, dry_run: bool) -> tuple[dict[str, dict], int]:
    drafts: list[ResaleEbayDraft] = []
    prep_errors: list[str] = []
    for row in rows:
        sku = str(row.get("SKU", "")).strip()
        try:
            drafts.append(ebay_draft(row))
        except ValueError as exc:
            prep_errors.append(f"{sku}: {exc}")

    if prep_errors:
        print(f"⚠️ eBay 準備エラー {len(prep_errors)} 件:")
        for msg in prep_errors[:5]:
            print(f"  - {msg}")

    if not drafts:
        print("❌ eBay 出品対象なし")
        return {}, len(prep_errors)

    if dry_run:
        print(f"[dry-run] eBay 出品予定: {len(drafts)} 件")
        for d in drafts[:5]:
            print(f"  - {d.sku} | ${d.price_value} | {d.title[:40]}")
        return {d.sku: {"listing_id": "dry-run"} for d in drafts}, len(prep_errors)

    validate_listing_policies()
    client = EbayClient()
    client.ensure_location()

    results: dict[str, dict] = {}
    ok = ng = 0
    for draft in drafts:
        try:
            pub = _publish_ebay(client, draft)
            results[draft.sku] = pub
            ok += 1
            print(f"✅ eBay {draft.sku} → listing {pub.get('listing_id', '?')}")
        except Exception as exc:  # noqa: BLE001
            ng += 1
            print(f"❌ eBay {draft.sku}: {exc}")
    print(f"🎉 eBay 成功 {ok} / 失敗 {ng}")
    return results, len(prep_errors) + ng


def _list_mercari(rows: list[dict], *, dry_run: bool) -> tuple[dict[str, dict], int]:
    drafts = []
    prep_errors = 0
    for row in rows:
        try:
            drafts.append(mercari_draft(row))
        except ValueError as exc:
            prep_errors += 1
            print(f"⚠️ {row.get('SKU', '?')}: {exc}")

    if not drafts:
        print("❌ メルカリ出品対象なし")
        return {}, prep_errors

    ts = date.today().strftime("%Y%m%d")
    out_path = OUTPUT_DIR / f"mercari_export_{ts}.csv"

    if dry_run:
        print(f"[dry-run] メルカリ CSV 予定: {len(drafts)} 件 → {out_path}")
        for d in drafts[:5]:
            print(f"  - {d.sku} | ¥{d.price_jpy:,} | {d.title[:30]}")
        return {d.sku: {"mode": "csv", "path": str(out_path)} for d in drafts}, prep_errors

    return publish_mercari(drafts, out_path, dry_run=False), prep_errors


def _list_rakuma(rows: list[dict], *, dry_run: bool) -> tuple[dict[str, dict], int]:
    drafts = []
    prep_errors = 0
    for row in rows:
        try:
            drafts.append(rakuma_draft(row))
        except ValueError as exc:
            prep_errors += 1
            print(f"⚠️ {row.get('SKU', '?')}: {exc}")

    if not drafts:
        print("❌ ラクマ出品対象なし")
        return {}, prep_errors

    ts = date.today().strftime("%Y%m%d")
    out_path = OUTPUT_DIR / f"rakuma_export_{ts}.csv"

    if dry_run:
        print(f"[dry-run] ラクマ CSV 予定: {len(drafts)} 件 → {out_path}")
        for d in drafts[:5]:
            print(f"  - {d.sku} | ¥{d.price_jpy:,} | {d.title[:30]}")
        return {d.sku: {"mode": "csv", "path": str(out_path)} for d in drafts}, prep_errors

    return publish_rakuma(drafts, out_path, dry_run=False), prep_errors


def main() -> None:
    args = parse_args()
    env = "Sandbox" if EBAY_SANDBOX else "Production"
    print(f"\n{'=' * 60}\n🚀 Resale: 自動出品 ({env})\n{'=' * 60}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    ensure_worksheet("Resale_Inventory", RESALE_HEADER)
    data = worksheet_dataframe("Resale_Inventory")
    all_rows = data.to_dict("records") if not data.empty else []

    channels_to_run: list[Channel] = []
    if args.channel == "all":
        channels_to_run = [Channel.EBAY, Channel.MERCARI, Channel.RAKUMA]
    else:
        channels_to_run = [Channel(args.channel)]

    all_listed: dict[str, dict] = {}
    listed_by_channel: dict[Channel, dict[str, dict]] = {}
    errors = 0

    for channel in channels_to_run:
        if channel == Channel.RAKUMA and args.channel == "all":
            data = worksheet_dataframe("Resale_Inventory")
            all_rows = data.to_dict("records") if not data.empty else all_rows

        pending = filter_pending_rows(all_rows, channel)
        if not pending:
            print(f"\n⏭️ {channel.value}: 出品待ち 0 件")
            continue

        print(f"\n📤 {channel.value}: {len(pending)} 件")
        if channel == Channel.EBAY:
            result, err = _list_ebay(pending, dry_run=args.dry_run)
        elif channel == Channel.MERCARI:
            result, err = _list_mercari(pending, dry_run=args.dry_run)
        else:
            result, err = _list_rakuma(pending, dry_run=args.dry_run)
        errors += err

        listed_by_channel[channel] = result
        all_listed.update(result)

    if all_listed and not args.dry_run:
        merged_rows = apply_listed_status_updates(all_rows, listed_by_channel)

        # メルカリ実出品後のみ → ラクマ自動ミラー（CSV export ではミラーしない）
        mercari_results = listed_by_channel.get(Channel.MERCARI, {})
        mercari_live = any(
            str(info.get("mode", "")).lower() == "browser" for info in mercari_results.values()
        )
        if mercari_live and mercari_results:
            from lib.resale.inventory import filter_rakuma_mirror_rows

            mirror_targets = filter_rakuma_mirror_rows(merged_rows)
            if mirror_targets:
                print(f"\n🪞 ラクマ自動ミラー: {len(mirror_targets)} 件")
                rakuma_result, rakuma_err = _list_rakuma(mirror_targets, dry_run=False)
                errors += rakuma_err
                if rakuma_result:
                    merged_rows = apply_listed_status_updates(
                        merged_rows, {Channel.RAKUMA: rakuma_result}
                    )

        _write_inventory_rows(merged_rows)

    log_path = OUTPUT_DIR / f"resale_list_{date.today().strftime('%Y%m%d')}.json"
    log_path.write_text(json.dumps(all_listed, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n📋 ログ: {log_path}")
    if all_listed and not args.dry_run:
        notify("Resale List", f"出品 {len(all_listed)} 件完了")

    pipeline_exit(errors=errors)


if __name__ == "__main__":
    main()
