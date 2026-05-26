"""Resale_Inventory シートスキーマと同期。"""
from __future__ import annotations

from datetime import date
from typing import Any

from lib.resale.channel_router import Channel, select_channel
from lib.resale.classifier import classify_product
from lib.resale.economics import (
    ArbitrageDecision,
    ProfitAnalysis,
    adjust_market_for_condition,
    analyze_listing,
    apply_price_floor,
    is_purchase_viable,
    min_viable_list_price,
)
from lib.resale.pricing import calculate_strategy_prices, jpy_to_usd
from lib.resale.procurement_gate import assess_procurement, format_buy_checklist
from lib.resale.templates import build_description, build_title
from lib.resale.sheets import write_table

RESALE_HEADER = [
    "SKU",
    "Title_JP",
    "Title_EN",
    "Brand",
    "Classification",
    "Condition",
    "Cost_JPY",
    "Market_Price_JPY",
    "Adjusted_Market_JPY",
    "Weight_g",
    "Primary_Channel",
    "Price_JPY",
    "Price_USD",
    "Mercari_Price_JPY",
    "Rakuma_Price_JPY",
    "Expected_Profit_JPY",
    "Margin_Pct",
    "Procurement_Score",
    "Buy_Grade",
    "Decision",
    "Decision_Lock",
    "Status",
    "Listed_At",
    "Sold_At",
    "Current_Channel",
    "Days_Listed",
    "Move_Count",
    "Ebay_Listing_ID",
    "Mercari_Listing_ID",
    "Rakuma_Listing_ID",
    "Title_For_Listing",
    "Description",
    "Image_URLs",
    "Source_URL",
    "Notes",
]

INTAKE_HEADER = [
    "SKU",
    "Title_JP",
    "Brand_Hint",
    "Condition",
    "Cost_JPY",
    "Market_Price_JPY",
    "Listing_Samples",
    "Market_Low",
    "Market_High",
    "Weight_g",
    "Source_URL",
    "Year_Hint",
    "Notes",
]


def _parse_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(str(value).replace(",", "").strip() or default)
    except ValueError:
        return default


def _parse_weight(value: Any) -> float:
    w = _parse_float(value, 500.0)
    return max(100.0, w)


def _row_to_list(row: dict[str, Any]) -> list:
    return [row.get(col, "") for col in RESALE_HEADER]


def _finalize_channel_price(
    strategy_price: int,
    cost_jpy: float,
    channel: Channel,
    adjusted_market: int,
    *,
    weight_g: float,
) -> tuple[int, ProfitAnalysis | None]:
    final, _note = apply_price_floor(
        strategy_price, cost_jpy, channel, adjusted_market, weight_g=weight_g
    )
    if final <= 0:
        return 0, None
    analysis = analyze_listing(
        cost_jpy, final, channel, weight_g=weight_g, adjusted_market_jpy=adjusted_market
    )
    return final, analysis


def process_intake_item(item: dict[str, Any]) -> dict[str, Any]:
    """仕入れ1件を分類・チャネル選択・利益計算まで処理。"""
    title_jp = str(item.get("Title_JP", "")).strip()
    brand_hint = str(item.get("Brand_Hint", "")).strip()
    year_hint = str(item.get("Year_Hint", "")).strip()
    condition = str(item.get("Condition", "B")).strip()
    cost_jpy = _parse_float(item.get("Cost_JPY", "0"))
    market_price = _parse_float(item.get("Market_Price_JPY", "0"))
    weight_g = _parse_weight(item.get("Weight_g", "500"))
    listing_samples = int(_parse_float(item.get("Listing_Samples", "0")))
    market_low = int(_parse_float(item.get("Market_Low", "0")))
    market_high = int(_parse_float(item.get("Market_High", "0")))

    classification = classify_product(title_jp, brand_hint=brand_hint, year_hint=year_hint)
    assignment = select_channel(classification.product_class, condition)
    channel = assignment.channel

    adjusted_market = adjust_market_for_condition(market_price, condition)
    strategies = calculate_strategy_prices(adjusted_market, condition)

    notes: list[str] = [assignment.reason]

    if market_price <= 0:
        decision = ArbitrageDecision.SKIP
        profit_jpy = 0
        margin_pct = 0.0
        mercari_final = rakuma_final = 0
        price_usd = ""
        primary_price = 0
        notes.append("相場未取得 → resale_research.py を実行")
    else:
        buy_ok, buy_msg = is_purchase_viable(cost_jpy, market_price, condition, channel, weight_g=weight_g)
        notes.append(buy_msg)

        strategy = strategies[channel.value]
        primary_price, analysis = _finalize_channel_price(
            strategy.price_jpy, cost_jpy, channel, adjusted_market, weight_g=weight_g
        )

        if not buy_ok or primary_price <= 0:
            decision = ArbitrageDecision.SKIP
            profit_jpy = 0
            margin_pct = 0.0
            price_usd = ""
            notes.append("仕入れ余地なし" if not buy_ok else "利益確保価格が相場超過")
        elif analysis:
            decision = analysis.decision
            profit_jpy = analysis.profit_jpy
            margin_pct = analysis.margin_pct
            price_usd = jpy_to_usd(primary_price) if channel == Channel.EBAY else ""
            notes.append(analysis.reason)
        else:
            decision = ArbitrageDecision.SKIP
            profit_jpy = 0
            margin_pct = 0.0
            price_usd = ""

        mercari_final, _ = _finalize_channel_price(
            strategies["mercari"].price_jpy, cost_jpy, Channel.MERCARI, adjusted_market, weight_g=weight_g
        )
        if mercari_final > 0:
            from lib.resale.pricing import calculate_rakuma_price

            rakuma_strategy = calculate_rakuma_price(mercari_final).price_jpy
        else:
            rakuma_strategy = strategies["rakuma"].price_jpy
        rakuma_final, _ = _finalize_channel_price(
            rakuma_strategy, cost_jpy, Channel.RAKUMA, adjusted_market, weight_g=weight_g
        )

    proc = assess_procurement(
        title_jp=title_jp,
        brand=classification.brand or brand_hint,
        product_class=classification.product_class,
        condition=condition,
        cost_jpy=cost_jpy,
        market_price_jpy=market_price,
        channel=channel,
        profit_jpy=profit_jpy,
        margin_pct=margin_pct,
        economics_decision=decision,
        listing_samples=listing_samples,
        market_low=market_low,
        market_high=market_high,
    )
    notes.append(f"仕入れ{proc.grade.value}({proc.score}点): {proc.product_type}")
    notes.append(format_buy_checklist(proc.grade))

    title_for_listing = build_title(
        title_jp, classification.brand, channel, title_en=str(item.get("Title_EN", ""))
    )
    description = build_description(title_jp, classification.brand, condition, channel)

    image_urls = str(item.get("Image_URLs", "")).strip()
    if not image_urls:
        from lib.resale.image_prep import prepare_sku_images

        prepared = prepare_sku_images(str(item.get("SKU", "")).strip())
        if prepared:
            image_urls = ",".join(prepared)

    status = "pending" if decision == ArbitrageDecision.GO else "skip"

    return {
        "SKU": str(item.get("SKU", "")).strip(),
        "Title_JP": title_jp,
        "Title_EN": str(item.get("Title_EN", "")).strip(),
        "Brand": classification.brand,
        "Classification": classification.product_class.value,
        "Condition": condition,
        "Cost_JPY": str(int(cost_jpy)) if cost_jpy else "",
        "Market_Price_JPY": str(int(market_price)) if market_price else "",
        "Adjusted_Market_JPY": str(adjusted_market),
        "Weight_g": str(int(weight_g)),
        "Primary_Channel": channel.value,
        "Price_JPY": str(primary_price) if primary_price else "",
        "Price_USD": price_usd,
        "Mercari_Price_JPY": str(mercari_final) if mercari_final else "",
        "Rakuma_Price_JPY": str(rakuma_final) if rakuma_final else "",
        "Expected_Profit_JPY": str(profit_jpy),
        "Margin_Pct": f"{margin_pct:.1f}",
        "Procurement_Score": str(proc.score),
        "Buy_Grade": proc.grade.value,
        "Decision": decision.value,
        "Decision_Lock": "",
        "Status": status,
        "Listed_At": "",
        "Sold_At": "",
        "Current_Channel": "",
        "Days_Listed": "",
        "Move_Count": "0",
        "Ebay_Listing_ID": "",
        "Mercari_Listing_ID": "",
        "Rakuma_Listing_ID": "",
        "Title_For_Listing": title_for_listing,
        "Description": description,
        "Image_URLs": image_urls,
        "Source_URL": str(item.get("Source_URL", "")).strip(),
        "Notes": "; ".join(notes),
    }


def _is_decision_locked(row: dict[str, Any]) -> bool:
    return str(row.get("Decision_Lock", "")).strip().upper() == "Y"


def _apply_decision(row: dict[str, Any], decision: str) -> None:
    if not _is_decision_locked(row):
        row["Decision"] = decision


def _preserve_locked_fields(processed: dict[str, Any], old: dict[str, Any] | None) -> dict[str, Any]:
    if not old:
        processed.setdefault("Decision_Lock", "")
        processed.setdefault("Sold_At", "")
        return processed
    processed["Decision_Lock"] = str(old.get("Decision_Lock", "")).strip()
    processed["Sold_At"] = str(old.get("Sold_At", "")).strip()
    if _is_decision_locked(old):
        processed["Decision"] = str(old.get("Decision", processed.get("Decision", "")))
    return processed


def _is_locked_status(status: str) -> bool:
    s = status.strip().lower()
    return s in ("sold", "liquidate") or s.startswith("listed") or s.startswith("csv_exported")


def sync_resale_inventory(
    intake_rows: list[dict[str, Any]],
    existing_rows: list[dict[str, Any]] | None = None,
    *,
    dry_run: bool = False,
) -> int:
    """Resale_Intake → Resale_Inventory へ同期。"""
    existing_by_sku: dict[str, dict[str, Any]] = {}
    if existing_rows:
        for row in existing_rows:
            sku = str(row.get("SKU", "")).strip()
            if sku:
                existing_by_sku[sku] = row

    merged: dict[str, list] = {}
    for sku, old in existing_by_sku.items():
        merged[sku] = _row_to_list(old)

    updated = 0
    for item in intake_rows:
        sku = str(item.get("SKU", "")).strip()
        if not sku:
            continue
        old = existing_by_sku.get(sku)
        if old and _is_locked_status(str(old.get("Status", ""))):
            continue
        processed = process_intake_item(item)
        processed = _preserve_locked_fields(processed, old)
        merged[sku] = _row_to_list(processed)
        updated += 1

    rows = list(merged.values())
    print(f"📦 Resale_Inventory: {len(rows)} 件 (新規/更新 {updated} 件)")

    if rows and not dry_run:
        write_table("Resale_Inventory", RESALE_HEADER, rows)

    return len(rows)


def _is_listable(row: dict[str, Any]) -> bool:
    status = str(row.get("Status", "")).strip().lower()
    if status in ("skip", "sold", "liquidate"):
        return False
    decision = str(row.get("Decision", "")).strip()
    return decision == ArbitrageDecision.GO.value


def filter_pending_rows(rows: list[dict[str, Any]], channel: Channel | None = None) -> list[dict[str, Any]]:
    """出品待ちかつ Decision=Go の行をフィルタ。"""
    result: list[dict[str, Any]] = []
    for row in rows:
        if not _is_listable(row):
            continue
        status = str(row.get("Status", "")).strip().lower()

        if channel == Channel.RAKUMA:
            if status not in ("listed_mercari", "pending_rakuma"):
                continue
            if str(row.get("Rakuma_Listing_ID", "")).strip():
                continue
            result.append(row)
            continue

        if channel == Channel.MERCARI:
            if status == "pending":
                primary = str(row.get("Primary_Channel", "")).strip().lower()
                if primary in ("mercari", ""):
                    result.append(row)
            elif status == "pending_mercari":
                result.append(row)
            continue

        if channel == Channel.EBAY:
            if status == "pending":
                primary = str(row.get("Primary_Channel", "")).strip().lower()
                if primary == "ebay":
                    result.append(row)
            elif status == "pending_ebay":
                result.append(row)
            continue

        if status != "pending":
            continue
        primary = str(row.get("Primary_Channel", "")).strip().lower()
        if channel and primary != channel.value:
            continue
        result.append(row)
    return result


def filter_rakuma_mirror_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return filter_pending_rows(rows, Channel.RAKUMA)


def _listing_status(channel: Channel, info: dict) -> tuple[str, bool]:
    """(Status, is_live_listing) — CSV は csv_exported、API/Browser は listed。"""
    mode = str(info.get("mode", "")).strip().lower()
    if mode == "csv" or info.get("path"):
        return f"csv_exported_{channel.value}", False
    if info.get("listing_id") or mode == "browser" or channel == Channel.EBAY:
        return f"listed_{channel.value}", True
    return f"listed_{channel.value}", True


def apply_listed_status_updates(
    all_rows: list[dict[str, Any]],
    listed_by_channel: dict[Channel, dict[str, dict]],
    *,
    today: date | None = None,
) -> list[dict[str, Any]]:
    ref = today or date.today()
    listed_lookup: dict[str, tuple[Channel, dict]] = {}
    for channel, results in listed_by_channel.items():
        for sku, info in results.items():
            listed_lookup[sku] = (channel, info)

    updated: list[dict[str, Any]] = []
    for row in all_rows:
        row = dict(row)
        sku = str(row.get("SKU", "")).strip()
        if sku in listed_lookup:
            channel, info = listed_lookup[sku]
            status, is_live = _listing_status(channel, info)
            row["Status"] = status
            row["Current_Channel"] = channel.value
            if is_live:
                row["Listed_At"] = ref.isoformat()
                row["Days_Listed"] = "0"
            export_path = str(info.get("path", "")).strip()
            if export_path:
                row["Notes"] = "; ".join(
                    p for p in (str(row.get("Notes", "")).strip(), f"CSV: {export_path}") if p
                )
            if channel == Channel.EBAY:
                row["Ebay_Listing_ID"] = info.get("listing_id", "")
            elif channel == Channel.MERCARI and is_live:
                row["Mercari_Listing_ID"] = info.get("listing_id", sku)
            elif channel == Channel.RAKUMA and is_live:
                row["Rakuma_Listing_ID"] = info.get("listing_id", sku)
        updated.append(row)
    return updated


def apply_circulation_update(row: dict[str, Any], plan: Any) -> dict[str, Any]:
    from lib.resale.circulation import CirculationAction

    updated = dict(row)
    cost_jpy = _parse_float(row.get("Cost_JPY", "0"))
    weight_g = _parse_weight(row.get("Weight_g", "500"))
    adjusted_market = int(_parse_float(row.get("Adjusted_Market_JPY", row.get("Market_Price_JPY", "0"))))
    channel = plan.to_channel or plan.from_channel

    updated["Move_Count"] = str(int(str(row.get("Move_Count", "0") or "0")) + 1)
    updated["Price_JPY"] = str(plan.new_price_jpy)

    if plan.action == CirculationAction.MOVE_CHANNEL and plan.to_channel:
        ch = plan.to_channel
        title_jp = str(row.get("Title_JP", ""))
        brand = str(row.get("Brand", ""))
        condition = str(row.get("Condition", "B"))
        title_en = str(row.get("Title_EN", ""))

        updated["Current_Channel"] = ch.value
        updated["Primary_Channel"] = ch.value
        updated["Status"] = f"pending_{ch.value}"
        updated["Listed_At"] = ""
        updated["Days_Listed"] = ""
        updated["Title_For_Listing"] = build_title(title_jp, brand, ch, title_en=title_en)
        updated["Description"] = build_description(title_jp, brand, condition, ch, title_en=title_en)
        if ch == Channel.RAKUMA:
            updated["Rakuma_Price_JPY"] = str(plan.new_price_jpy)
        else:
            updated["Mercari_Price_JPY"] = str(plan.new_price_jpy)
        if ch == Channel.EBAY:
            updated["Price_USD"] = jpy_to_usd(plan.new_price_jpy)
        analysis = analyze_listing(
            cost_jpy, plan.new_price_jpy, ch, weight_g=weight_g, adjusted_market_jpy=adjusted_market
        )
        updated["Expected_Profit_JPY"] = str(analysis.profit_jpy)
        updated["Margin_Pct"] = f"{analysis.margin_pct:.1f}"
        _apply_decision(updated, analysis.decision.value)
        updated["Notes"] = f"{plan.reason}; {analysis.reason}"
    elif plan.action in (CirculationAction.DISCOUNT, CirculationAction.FINAL_MARKDOWN):
        floor = min_viable_list_price(cost_jpy, Channel.RAKUMA, weight_g=weight_g)
        safe_price = max(plan.new_price_jpy, floor) if floor > 0 else plan.new_price_jpy
        updated["Rakuma_Price_JPY"] = str(safe_price)
        updated["Price_JPY"] = str(safe_price)
        analysis = analyze_listing(cost_jpy, safe_price, Channel.RAKUMA, weight_g=weight_g)
        updated["Expected_Profit_JPY"] = str(analysis.profit_jpy)
        updated["Margin_Pct"] = f"{analysis.margin_pct:.1f}"
        _apply_decision(updated, analysis.decision.value)
        updated["Notes"] = f"{plan.reason}; {analysis.reason}"
    elif plan.action == CirculationAction.LIQUIDATE:
        ch = plan.from_channel
        safe_price = plan.new_price_jpy
        updated["Status"] = "liquidate"
        updated["Current_Channel"] = ch.value
        updated["Price_JPY"] = str(safe_price)
        if ch == Channel.RAKUMA:
            updated["Rakuma_Price_JPY"] = str(safe_price)
        elif ch == Channel.MERCARI:
            updated["Mercari_Price_JPY"] = str(safe_price)
        elif ch == Channel.EBAY:
            updated["Price_USD"] = jpy_to_usd(safe_price)
        analysis = analyze_listing(cost_jpy, safe_price, ch, weight_g=weight_g, adjusted_market_jpy=adjusted_market)
        updated["Expected_Profit_JPY"] = str(analysis.profit_jpy)
        updated["Margin_Pct"] = f"{analysis.margin_pct:.1f}"
        _apply_decision(updated, analysis.decision.value)
        updated["Notes"] = f"{plan.reason}; 損益分岐点¥{safe_price:,}"
    return updated