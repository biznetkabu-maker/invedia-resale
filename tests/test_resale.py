"""リセール自動出品パイプラインのテスト。"""
from __future__ import annotations

from datetime import date

import pytest

from lib.resale.classifier import ProductClass, classify_product
from lib.resale.channel_router import Channel, select_channel
from lib.resale.pricing import (
    calculate_ebay_price,
    calculate_mercari_price,
    calculate_rakuma_price,
    calculate_strategy_prices,
    jpy_to_usd,
)
from lib.resale.economics import (
    ArbitrageDecision,
    adjust_market_for_condition,
    analyze_listing,
    is_purchase_viable,
    min_viable_list_price,
    net_proceeds,
)
from lib.resale.circulation import CirculationAction, evaluate_circulation
from lib.resale.procurement_gate import BuyGrade, assess_procurement
from lib.resale.sold_sync import mark_rows_sold
from lib.resale.inventory import (
    apply_circulation_update,
    apply_listed_status_updates,
    filter_pending_rows,
    process_intake_item,
    sync_resale_inventory,
)
from lib.markets.mercari import row_to_draft as mercari_draft
from lib.markets.rakuma import row_to_draft as rakuma_draft
from lib.markets.resale_ebay import row_to_draft as ebay_draft


class TestClassifier:
    def test_high_brand(self):
        result = classify_product("PRADA レザーバッグ 美品")
        assert result.product_class == ProductClass.HIGH_BRAND

    def test_vintage_priority(self):
        result = classify_product("90s GUCCI ヴィンテージ ジャケット")
        assert result.product_class == ProductClass.VINTAGE

    def test_no_vintage_false_positive_on_price(self):
        result = classify_product("COACH バッグ 20000円相当")
        assert result.product_class != ProductClass.VINTAGE


class TestEconomics:
    def test_adjusted_market_by_condition(self):
        assert adjust_market_for_condition(10000, "B") == 8200

    def test_net_proceeds_mercari(self):
        proceeds = net_proceeds(10000, Channel.MERCARI, weight_g=500)
        assert proceeds == 10000 - 1000 - 750

    def test_min_viable_list_price(self):
        floor = min_viable_list_price(5000, Channel.MERCARI, weight_g=500)
        assert floor > 5000

    def test_purchase_viable(self):
        ok, _ = is_purchase_viable(5000, 10000, "B", Channel.MERCARI, weight_g=500)
        assert ok is True

    def test_purchase_not_viable_over_market(self):
        ok, msg = is_purchase_viable(12000, 10000, "A", Channel.MERCARI, weight_g=500)
        assert ok is False
        assert "実効相場" in msg

    def test_analyze_skip_on_loss(self):
        analysis = analyze_listing(8000, 5000, Channel.MERCARI, weight_g=500, adjusted_market_jpy=5000)
        assert analysis.decision == ArbitrageDecision.SKIP


class TestPricing:
    def test_ebay_premium_over_adjusted(self):
        adjusted = adjust_market_for_condition(10000, "A")
        result = calculate_ebay_price(adjusted, "A")
        assert result.price_jpy == 25000

    def test_rakuma_premium(self):
        assert calculate_rakuma_price(2000).price_jpy == 2200


class TestProcurement:
    def test_grade_a_good_spread(self):
        result = assess_procurement(
            title_jp="PRADA レザーバッグ",
            brand="PRADA",
            product_class=ProductClass.HIGH_BRAND,
            condition="A",
            cost_jpy=30000,
            market_price_jpy=80000,
            channel=Channel.EBAY,
            profit_jpy=50000,
            margin_pct=25.0,
            economics_decision=ArbitrageDecision.GO,
            listing_samples=8,
            market_low=70000,
            market_high=90000,
        )
        assert result.grade in (BuyGrade.A, BuyGrade.B)
        assert result.score >= 45

    def test_grade_c_no_market(self):
        result = assess_procurement(
            title_jp="COACH バッグ",
            brand="COACH",
            product_class=ProductClass.MIDDLE_BRAND,
            condition="B",
            cost_jpy=5000,
            market_price_jpy=0,
            channel=Channel.MERCARI,
        )
        assert result.grade == BuyGrade.C
        assert result.score == 0


class TestIntake:
    def test_process_viable_item(self):
        item = {
            "SKU": "PRD-001",
            "Title_JP": "PRADA レザーバッグ",
            "Condition": "A",
            "Cost_JPY": "50000",
            "Market_Price_JPY": "80000",
            "Weight_g": "400",
        }
        result = process_intake_item(item)
        assert result["Decision"] == "Go"
        assert int(result["Expected_Profit_JPY"]) > 0
        assert result["Buy_Grade"] in ("A", "B")
        assert int(result["Procurement_Score"]) > 0
        assert result["Status"] == "pending"

    def test_process_skip_overpriced_cost(self):
        item = {
            "SKU": "BAD-001",
            "Title_JP": "COACH バッグ",
            "Condition": "B",
            "Cost_JPY": "15000",
            "Market_Price_JPY": "10000",
        }
        result = process_intake_item(item)
        assert result["Decision"] == "Skip"
        assert result["Status"] == "skip"

    def test_process_skip_no_market(self):
        result = process_intake_item({"SKU": "X", "Title_JP": "COACH", "Cost_JPY": "1000"})
        assert result["Decision"] == "Skip"


class TestCirculation:
    def test_ebay_30day_move(self):
        row = {
            "SKU": "TEST-001",
            "Status": "listed_ebay",
            "Listed_At": "2026-01-01",
            "Current_Channel": "ebay",
            "Cost_JPY": "30000",
            "Market_Price_JPY": "80000",
            "Adjusted_Market_JPY": "80000",
            "Weight_g": "400",
            "Condition": "A",
            "Classification": "high_brand",
            "Move_Count": "0",
        }
        plan = evaluate_circulation(row, today=date(2026, 2, 5))
        assert plan is not None
        assert plan.action == CirculationAction.MOVE_CHANNEL

    def test_no_move_if_unprofitable(self):
        row = {
            "SKU": "TEST-LOSS",
            "Status": "listed_ebay",
            "Listed_At": "2026-01-01",
            "Current_Channel": "ebay",
            "Cost_JPY": "90000",
            "Market_Price_JPY": "80000",
            "Adjusted_Market_JPY": "80000",
            "Weight_g": "400",
            "Condition": "A",
            "Classification": "high_brand",
            "Move_Count": "0",
        }
        plan = evaluate_circulation(row, today=date(2026, 2, 5))
        assert plan is None


class TestListedStatusMerge:
    def test_multi_channel_merge(self):
        rows = [
            {"SKU": "EBAY-1", "Status": "pending", "Decision": "Go", "Primary_Channel": "ebay"},
            {"SKU": "MER-1", "Status": "pending", "Decision": "Go", "Primary_Channel": "mercari"},
        ]
        merged = apply_listed_status_updates(
            rows,
            {
                Channel.EBAY: {"EBAY-1": {"listing_id": "123"}},
                Channel.MERCARI: {"MER-1": {"mode": "csv", "path": "out.csv"}},
            },
            today=date(2026, 5, 25),
        )
        by_sku = {r["SKU"]: r for r in merged}
        assert by_sku["EBAY-1"]["Status"] == "listed_ebay"
        assert by_sku["MER-1"]["Status"] == "csv_exported_mercari"


class TestPendingFilters:
    def test_skip_items_not_listed(self):
        rows = [{"SKU": "S-1", "Status": "pending", "Decision": "Skip", "Primary_Channel": "mercari"}]
        assert filter_pending_rows(rows, Channel.MERCARI) == []

    def test_pending_rakuma_after_circulation(self):
        rows = [{"SKU": "R-1", "Status": "pending_rakuma", "Decision": "Go", "Rakuma_Listing_ID": ""}]
        assert len(filter_pending_rows(rows, Channel.RAKUMA)) == 1


class TestSoldSync:
    def test_mark_rows_sold(self):
        rows = [{"SKU": "A1", "Status": "listed_mercari", "Listed_At": "2026-05-01"}]
        sold = [{"SKU": "A1", "Sold_Channel": "mercari", "Sold_At": "2026-05-25"}]
        updated, n, newly = mark_rows_sold(rows, sold)
        assert n == 1
        assert newly == {"A1"}
        assert updated[0]["Status"] == "sold"
        assert updated[0]["Listed_At"] == "2026-05-01"
        assert updated[0]["Sold_At"] == "2026-05-25"

    def test_ebay_sold_skips_already_sold(self):
        from lib.resale.sold_sync import sync_ebay_sold

        rows = [{"SKU": "E1", "Status": "sold"}]
        assert sync_ebay_sold(rows) == []


class TestDecisionLock:
    def test_preserve_on_intake(self):
        intake = [{"SKU": "X1", "Title_JP": "bag", "Cost_JPY": "1000", "Condition": "B", "Market_Price_JPY": "5000"}]
        existing = [{
            "SKU": "X1", "Status": "pending", "Decision": "Go", "Decision_Lock": "Y",
            "Title_JP": "old", "Cost_JPY": "1000",
        }]
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr("lib.resale.inventory.write_table", lambda *a, **k: None)
            sync_resale_inventory(intake, existing, dry_run=True)
        # processed in dry_run still updates merged dict internally - test via _preserve_locked_fields
        from lib.resale.inventory import _preserve_locked_fields, process_intake_item

        processed = process_intake_item(intake[0])
        merged = _preserve_locked_fields(processed, existing[0])
        assert merged["Decision"] == "Go"
        assert merged["Decision_Lock"] == "Y"


class TestLiquidate:
    def test_apply_liquidate_status(self):
        from lib.resale.circulation import CirculationAction, CirculationPlan

        row = {
            "SKU": "L1", "Status": "listed_rakuma", "Cost_JPY": "5000",
            "Condition": "B", "Market_Price_JPY": "8000", "Adjusted_Market_JPY": "6560",
            "Weight_g": "500", "Move_Count": "3",
        }
        plan = CirculationPlan(
            sku="L1",
            action=CirculationAction.LIQUIDATE,
            from_channel=Channel.RAKUMA,
            to_channel=None,
            days_listed=90,
            new_price_jpy=6200,
            reason="滞留3回",
        )
        updated = apply_circulation_update(row, plan)
        assert updated["Status"] == "liquidate"
        assert updated["Price_JPY"] == "6200"


class TestMercariCsvImages:
    def test_image_url_in_csv(self, tmp_path):
        from lib.markets.mercari import MercariListingDraft, export_csv

        draft = MercariListingDraft(
            sku="M1",
            title="test",
            description="desc",
            price_jpy=5000,
            condition="B",
            category="middle_brand",
            image_urls=("https://example.com/a.jpg",),
        )
        out = tmp_path / "m.csv"
        export_csv([draft], out)
        text = out.read_text(encoding="utf-8-sig")
        assert "https://example.com/a.jpg" in text


class TestUrlIntake:
    def test_extract_meta(self):
        from lib.resale.url_intake import _extract_meta

        html = (
            '<meta property="og:title" content="COACH バッグ 美品" />'
            '<span>¥12,800</span>'
        )
        title, price = _extract_meta(html)
        assert title == "COACH バッグ 美品"
        assert price == 12800

    def test_detect_platform(self):
        from lib.resale.url_intake import _detect_platform

        assert _detect_platform("https://jp.mercari.com/item/m123") == "mercari"
        assert _detect_platform("https://page.auctions.yahoo.co.jp/jp/auction/1") == "yahoo"


class TestNotify:
    def test_notify_skips_without_webhook(self, monkeypatch):
        from lib.notify import notify

        monkeypatch.delenv("NOTIFY_WEBHOOK_URL", raising=False)
        assert notify("title", "msg") is False


class TestResaleSheetConfig:
    def test_resale_sheet_name_from_file(self):
        from config.settings import RESALE_SHEET_NAME

        assert RESALE_SHEET_NAME == "Invedia.resale"

    def test_resale_sheets_module_bound(self):
        from config.settings import RESALE_SHEET_NAME
        from lib.resale.sheets import RESALE_SHEET_NAME as module_name

        assert module_name == RESALE_SHEET_NAME


class TestConditionMapping:
    def test_mercari_a_not_new(self):
        from lib.resale.condition_mapping import mercari_condition_label

        assert mercari_condition_label("A") == "未使用に近い"
        assert "新品" not in mercari_condition_label("A")

    def test_ebay_used_condition(self):
        from lib.resale.condition_mapping import ebay_inventory_condition

        assert ebay_inventory_condition("A") == "USED_EXCELLENT"
        assert ebay_inventory_condition("B") == "USED_GOOD"


class TestOutlierFilter:
    def test_removes_high_outlier(self):
        from lib.resale.outlier import filter_price_outliers

        filtered = filter_price_outliers([5000, 6000, 6500, 7000, 6800, 6900, 500000], min_samples=4)
        assert 500000 not in filtered
        assert len(filtered) >= 3

    def test_disabled_when_multiplier_zero(self):
        from lib.resale.outlier import filter_price_outliers

        prices = [100, 200, 300, 99999]
        assert filter_price_outliers(prices, iqr_multiplier=0) == prices


class TestSoldDelist:
    def test_ebay_withdraw_when_sold_on_mercari(self, monkeypatch):
        from lib.resale.sold_delist import delist_other_channels

        calls: list[str] = []

        def fake_end(sku, channel, *, dry_run=False):
            calls.append(sku)
            return True

        monkeypatch.setattr("lib.resale.channel_actions.end_channel_listing", fake_end)
        row = {
            "SKU": "SKU-1",
            "Status": "listed_mercari",
            "Ebay_Listing_ID": "12345",
            "Notes": "",
        }
        updated, msgs = delist_other_channels(row, "mercari")
        assert "SKU-1" in calls
        assert updated["Ebay_Listing_ID"] == ""
        assert any("eBay delist OK" in m for m in msgs)

    def test_manual_flag_for_mercari_when_sold_on_ebay(self, monkeypatch):
        from lib.resale.sold_delist import delist_other_channels

        monkeypatch.setattr(
            "lib.resale.channel_actions.end_channel_listing",
            lambda *a, **k: True,
        )
        row = {
            "SKU": "SKU-2",
            "Status": "listed_mercari",
            "Current_Channel": "mercari",
            "Ebay_Listing_ID": "",
            "Notes": "",
        }
        updated, _msgs = delist_other_channels(row, "ebay")
        assert "要delist: メルカリ" in updated["Notes"]


class TestDealScanSheet:
    def test_deal_candidates_to_rows(self):
        from lib.resale.deal_scanner import DEAL_SCAN_HEADER, DealCandidate, deal_candidates_to_rows

        rows = deal_candidates_to_rows(
            [
                DealCandidate(
                    "COACH バッグ",
                    8000,
                    5000,
                    12,
                    "mercari",
                    "仕入れ余地あり",
                    "B",
                    4000,
                    "2026-05-25T10:00:00",
                )
            ]
        )
        assert len(rows) == 1
        assert len(rows[0]) == len(DEAL_SCAN_HEADER)
        assert rows[0][1] == "COACH バッグ"
        assert rows[0][8] == "仕入れ余地あり"


class TestExport:
    def test_jpy_to_usd(self):
        assert jpy_to_usd(10000) == "66.99"

    def test_ebay_draft(self, monkeypatch):
        import lib.markets.resale_ebay as resale_ebay

        monkeypatch.setattr(resale_ebay, "EBAY_DEFAULT_IMAGE_URL", "https://example.com/img.jpg", raising=False)
        draft = ebay_draft({
            "SKU": "E-001",
            "Title_JP": "PRADA バッグ",
            "Title_EN": "PRADA Bag",
            "Brand": "PRADA",
            "Condition": "A",
            "Price_JPY": "200000",
            "Price_USD": "1339.99",
        })
        assert draft.price_value == "1339.99"
        assert draft.condition == "USED_EXCELLENT"
