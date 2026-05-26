# Invedia Resale パイプライン 仕様書

**版:** 1.5  
**対象:** 中古転売自動化（eBay / メルカリ / ラクマ）  
**最終更新:** 2026年5月

---

## 1. 概要

### 1.1 目的

国内仕入れ（メルカリ・ヤフオク・リサイクルショップ等）から取得した中古品を、**分類 → チャネル選択 → 価格設定 → 出品 → 30日循環** まで自動化する。Google スプレッドシートを在庫の司令塔とし、Python スクリプト群で処理する。

### 1.2 事業モデル

| 軸 | 内容 |
|----|------|
| 仕入れ | メルカリ / ヤフオク / リサイクルショップ（店舗・実物） |
| 販売 | eBay（海外・高単価） / メルカリ（国内回転） / ラクマ（ミラー・利益率UP） |
| 主軸商材 | ブランドバッグ・アクセ・財布 |
| サブ商材 | ゲーム・カメラ |

### 1.3 自動化の境界

| 区分 | 内容 |
|------|------|
| **自動** | 相場取得、分類、利益計算、出品、循環、売却同期、通知 |
| **人のみ** | 仕入れ候補の目視発見、真贋・状態の最終判断、撮影、発送・梱包 |

目視発見基準は [仕入れ候補_目視発見基準.md](./仕入れ候補_目視発見基準.md) を参照。

---

## 2. システム構成

### 2.1 アーキテクチャ

```
[人] 目視発見 → Resale_Intake（シート入力 / URL）
        ↓
resale_import_urls.py → research → prepare_images → intake
  → sync_sold → circulate → list
        ↓
[人] 発送・梱包

FULL AUTO: resale_auto.py（上記 7 ステップ一括・Intake 入力後）
相場スキャン: resale_scan_deals.py（週1・[S] 別実行 → Resale_Deal_Scan）
入口: invedia_resale.bat — 日常 [0] FULL AUTO
```

### 2.2 主要モジュール（`lib/resale/`）

| モジュール | 責務 |
|-----------|------|
| `classifier.py` | 4分類（high_brand / vintage / middle_brand / accessory_925） |
| `channel_router.py` | 初回チャネル選択、30日移動先、ミラー先 |
| `pricing.py` | チャネル別戦略価格、心理価格、USD 換算 |
| `economics.py` | 手数料・送料込み利益、Go/Review/Skip、仕入れ上限 |
| `procurement_gate.py` | 仕入れスコア（0–100）、Buy_Grade A/B/C |
| `circulation.py` | 30日/60日ルール、値下げ、LIQUIDATE |
| `inventory.py` | Resale_Inventory スキーマ、intake 処理、ステータス更新 |
| `templates.py` | 出品タイトル・説明文 |
| `url_intake.py` | 仕入れ URL のメタ情報取得 |
| `deal_scanner.py` | ウォッチリストキーワードの相場スキャン → `Resale_Deal_Scan` 保存 |
| `image_prep.py` | 出品用画像リサイズ |
| `channel_actions.py` | チャネル移動時の eBay 出品停止 |
| `sold_sync.py` | sold ステータス反映、eBay 注文同期 |
| `sold_delist.py` | 売却確定時の他チャネル delist（eBay API + 国内 PF 手動フラグ） |
| `outlier.py` | 相場価格の IQR 外れ値除去 |
| `browser_listing.py` | Playwright によるメルカリ/ラクマ出品 |

### 2.3 設定ファイル

| ファイル | 内容 |
|----------|------|
| `config/resale_rules.json` | 分類・チャネル・経済性・価格・仕入れスコア |
| `config/resale_watchlist.json` | 相場スキャン用キーワード |
| `config/resale_sheet_name.txt` | Resale 専用スプレッドシート名（Shopee とは別冊） |
| `config/mercari_scrape.json` | メルカリ売切れ相場スクレイプ（IQR 外れ値設定含む） |
| `config/product_models.json` | 商品モデル辞書（任意） |

---

## 3. データモデル

### 3.1 Resale_Intake（仕入れ入力）

| 列 | 型 | 必須 | 説明 |
|----|-----|------|------|
| SKU | 文字列 | ○ | 一意 ID。**必須**（空行は intake でスキップ）。形式・店コードは [仕入れ候補_目視発見基準.md](./仕入れ候補_目視発見基準.md) §6 参照（例: `R-BK-001`） |
| Title_JP | 文字列 | ○ | 商品名（URL 取込可） |
| Brand_Hint | 文字列 | - | ブランドヒント |
| Condition | 文字列 | ○ | A / A- / B / C |
| Cost_JPY | 数値 | ○ | 仕入れ値（円） |
| Market_Price_JPY | 数値 | 推奨 | 相場（research 後 or 手入力） |
| Listing_Samples | 数値 | - | 相場サンプル件数 |
| Market_Low | 数値 | - | 相場下限 |
| Market_High | 数値 | - | 相場上限 |
| Weight_g | 数値 | - | 重量（既定 500g） |
| Source_URL | URL | - | 仕入れ元 URL |
| Year_Hint | 文字列 | - | ヴィンテージ判定用 |
| Notes | 文字列 | - | メモ |

**SKU 運用（実装準拠）:**

- `sync_resale_inventory` は **SKU 空行を処理しない**（自動採番なし）
- 物理1個 = SKU 1行。売却済み SKU の使い回し禁止
- 店舗仕入れ時は `R-{店コード}-{連番3桁}`（`BK` / `TF` / `TFK` / `WM` 等）

### 3.2 Resale_Inventory（在庫・出品管理）

| 列 | 説明 |
|----|------|
| SKU | 一意 ID |
| Title_JP / Title_EN | 日本語・英語タイトル |
| Brand / Classification | ブランド・4分類 |
| Condition | 状態 |
| Cost_JPY | 仕入れ値 |
| Market_Price_JPY / Adjusted_Market_JPY | 生相場 / 状態補正後相場 |
| Weight_g | 重量 |
| Primary_Channel | 初回出品チャネル |
| Price_JPY / Price_USD | 出品価格 |
| Mercari_Price_JPY / Rakuma_Price_JPY | チャネル別価格 |
| Expected_Profit_JPY / Margin_Pct | 期待利益・利益率 |
| Procurement_Score / Buy_Grade | 仕入れスコア（0–100）/ A・B・C |
| Decision | Go / Review / Skip |
| Decision_Lock | **Y** で Decision 固定 |
| Status | pending / csv_exported_* / listed_* / liquidate / sold 等 |
| Listed_At | 実出品日 |
| Sold_At | 売却日 |
| Listed_At / Current_Channel / Days_Listed / Move_Count | 出品日・現在チャネル・経過日・移動回数 |
| Ebay_Listing_ID / Mercari_Listing_ID / Rakuma_Listing_ID | 各 PF の出品 ID |
| Title_For_Listing / Description | 出品用テキスト |
| Image_URLs | 画像 URL（カンマ区切り） |
| Source_URL / Notes | 仕入れ元・メモ |

### 3.3 Resale_Deal_Scan（仕入れ候補スキャン結果）

`resale_scan_deals.py` がウォッチリスト各キーワードの相場チェック結果を保存。実行のたびに**全件置換**。

| 列 | 説明 |
|----|------|
| Scanned_At | スキャン日時 |
| Keyword | 検索キーワード |
| Condition | 想定状態（A/B/C） |
| Channel | 想定販売チャネル |
| Market_Median_JPY | 売切れ相場中央値 |
| Max_Buy_JPY | 仕入れ上限（economics 計算） |
| Listing_Samples | 相場サンプル件数 |
| Target_Cost_JPY | ウォッチリストの目標仕入れ値 |
| Note | 仕入れ余地あり / 相場高め / エラー |

### 3.4 Resale_Sold（売却記録）

| 列 | 説明 |
|----|------|
| SKU | 在庫 ID |
| Sold_Channel | 売却チャネル（ebay / mercari / rakuma） |
| Sold_Price_JPY | 売却価格（任意） |
| Sold_At | 売却日 |
| Notes | メモ |

`resale_sync_sold.py` が eBay 注文 API とマージし、`Resale_Inventory` の `Status=sold`・`Sold_At` を更新。

### 3.5 Listing_Samples（相場リサーチ結果）

`resale_research.py` がメルカリ売切れ相場を Intake 行に反映。Intake 時の `Market_Price_JPY`・`Listing_Samples` の根拠となる。

---

## 4. ビジネスロジック仕様

### 4.1 商品分類（classifier）

優先順位:

1. **vintage** — タイトル/年ヒントにヴィンテージキーワード（90s, ヴィンテージ, 古着 等）。数字埋もれ誤検知防止あり（例: `20000円` → `2000` 誤マッチしない）
2. **high_brand** — PRADA, GUCCI, HERMES 等（`resale_rules.json` の high_brand リスト）
3. **accessory_925** — TIFFANY, 925, SV925 等
4. **middle_brand** — COACH, MICHAEL KORS 等
5. **unknown** — 上記いずれにも該当しない

### 4.2 チャネル選択（channel_router）

**初回出品:**

| 条件 | チャネル |
|------|----------|
| high_brand / vintage / accessory_925 + 状態 A/A- | eBay |
| middle_brand + 状態 B/C | メルカリ |
| high_brand 等 + 状態 B/C | メルカリ（also_categories） |
| その他 | メルカリ（デフォルト） |

**ラクマは初回出品先にならない。** メルカリ出品成功後に自動ミラー。

**30日循環:**

| 現在 | 経過日 | アクション |
|------|--------|-----------|
| eBay | ≥ 30日 | メルカリへ移動（eBay withdraw） |
| メルカリ | ≥ 30日 | ラクマへミラー |
| ラクマ | ≥ 60日 | 値下げ（10%）→ 再滞留で最終値下げ（20%） |
| Move_Count ≥ 3 | - | LIQUIDATE（損益分岐点で整理） |

### 4.3 利益計算（economics）

**総コスト:** 仕入れ値 + 梱包資材（既定 ¥100）

**チャネル別コスト（既定）:**

| チャネル | 手数料 | 送料（500g以下） |
|----------|--------|------------------|
| eBay | 15% | ¥2,800 |
| メルカリ | 10% | ¥750 |
| ラクマ | 6% | ¥750 |

重量超過: 500g ごとに +¥150

**状態補正係数（実効相場）:**

| 状態 | 係数 |
|------|------|
| A | 1.00 |
| A- | 0.92 |
| B | 0.82 |
| C | 0.68 |

**Decision 判定:**

| 条件 | Decision |
|------|----------|
| 利益 ≥ ¥1,500 かつ 利益率 ≥ 12% | Go |
| 利益 ≥ 0 かつ 利益率 ≥ 8% | Review |
| それ以外 | Skip |

**仕入れ上限:** 実効相場 × max_buy_ratio（65%）を超える仕入れは不可

### 4.4 価格設定（pricing）

- eBay: 実効相場 × 状態別倍率（A: 2.5, A-: 2.0, B: 1.5）
- メルカリ: 実効相場 − 3%
- ラクマ: メルカリ価格 + 8%（ミラー時 +5〜10%）
- 心理価格: ¥999, ¥1,499 … ¥19,999 等に丸め
- 循環時: 10% / 20% 値下げ（赤字防止の floor あり）

### 4.5 相場取得（market_research）

**メルカリ売り切れ** 出品のみ（Yahoo/楽天フォールバックなし）。

| 設定 | 既定 | 説明 |
|------|------|------|
| `MERCARI_SOLD_PAGE_SIZE` | 30 | 1ページあたり件数 |
| `MERCARI_SOLD_MAX_PAGES` | 1 | 取得ページ数 |
| `outlier_iqr_multiplier` | 1.5 | IQR 外れ値除去（0 で無効） |
| `outlier_min_samples` | 4 | 外れ値除去を適用する最低サンプル数 |

`Market_Price_JPY` = 売り切れ価格の **中央値**（IQR フィルタ後）。取得失敗時は手入力または URL ヒント。

※ `lib/scraper.py`（Yahoo/楽天・JANベース）は Shopee パイプライン専用。リセールでは使わない。

### 4.6 仕入れスコア（procurement_gate）

需要予測は行わない。**価格差・相場の厚み・ブランド・状態** のみで 0–100 点。

| 要素 | 最大配点（目安） |
|------|------------------|
| 仕入れ余地（spread） | 35 |
| 出品利益（economics Decision） | 25 |
| ブランド需要 | 16 |
| 商材タイプ | 10 |
| 相場サンプル厚み | 10 |
| 状態×チャネル適合 | 10 |

**Buy_Grade:**

| Grade | 条件 |
|-------|------|
| A | スコア ≥ 70 かつ Decision = Go |
| B | スコア ≥ 45 または Decision = Review |
| C | スコア < 45 または Decision = Skip |

### 4.7 ステータス遷移

```
pending → listed_ebay / listed_mercari
listed_mercari → pending_rakuma → listed_rakuma（ミラー）
listed_* → sold（sync_sold + 他チャネル delist）
listed_ebay → pending（circulate: メルカリ移動）
listed_mercari → pending_rakuma（circulate: ラクマ移動）
```

**保護ルール:** `listed_*` / `sold` 行は intake 再実行で上書きしない。

---

## 5. 外部連携

### 5.1 eBay

- Inventory API: 在庫登録・オファー作成・公開
- Fulfillment API: 注文取得（sold 同期）
- 循環時: `withdraw_offer` / `withdraw_sku`

### 5.2 メルカリ / ラクマ

| モード | 環境変数 | 動作 |
|--------|----------|------|
| CSV | `MERCARI_LIST_MODE=csv` | CSV 出力（手動アップロード） |
| Browser | `MERCARI_LIST_MODE=browser` | Playwright 自動出品 |

セッション: `resale_browser_login.py` で Cookie 保存

### 5.4 売却時 delist（sold_delist）

`resale_sync_sold.py` が新規 sold 確定時に `delist_other_channels()` を実行。

| 売却チャネル | 他チャネルが live の場合 |
|-------------|-------------------------|
| 任意 | **eBay** — `withdraw_sku` API で出品停止、`Ebay_Listing_ID` クリア |
| 任意 | **メルカリ / ラクマ** — API なし。`Notes` に「要delist: …（売却済み）」を追記 |

ミラー出品中の二重販売を防ぐ。国内 PF の delist は人が手動で対応。

### 5.5 通知

- `NOTIFY_WEBHOOK_URL` — Discord Webhook または汎用 JSON Webhook
- トリガー: FULL AUTO 完了/失敗、出品完了、循環実行、売却 delist（要手動含む）

---

## 6. 非機能要件

| 項目 | 仕様 |
|------|------|
| OS | Windows 10/11 |
| Python | 3.10+ |
| 依存 | requests, gspread, pandas, playwright, Pillow |
| テスト | `tests/test_resale.py` + `tests/test_mercari_sold_scraper.py`（45件） |
| dry-run | 全スクリプト `--dry-run` 対応（シート書き込みなし） |
| ログ | `logs/resale_*.log` |

---

## 7. 設定変更ガイド

| 変更したい内容 | 編集先 |
|----------------|--------|
| ブランドリスト | `resale_rules.json` → classification |
| 手数料・最低利益 | `resale_rules.json` → economics |
| 30日閾値 | `resale_rules.json` → channel_rules |
| 仕入れスコア閾値 | `resale_rules.json` → procurement |
| 相場スキャンキーワード | `resale_watchlist.json` |
| メルカリ相場・外れ値 | `mercari_scrape.json` |
| eBay 認証 | `.env` + `config/ebay_tokens.json` |

---

## 8. 改訂履歴

| 版 | 日付 | 内容 |
|----|------|------|
| 1.0 | 2026-05 | 初版（3チャネル完全自動化・仕入れスコア・FULL AUTO） |
| 1.1 | 2026-05 | Phase C: 売却時 delist、Resale_Deal_Scan、IQR 外れ値除去 |
| 1.2 | 2026-05 | Resale 専用スプレッドシート（`INVIDIA_RESALE_SHEET_NAME`） |
| 1.3 | 2026-05 | bat 2本化・メニュー簡素化（ランチャー廃止） |
| 1.4 | 2026-05 | FULL AUTO 7ステップ化（scan_deals は [S] 別実行） |
| 1.5 | 2026-05 | SKU 必須化・自動生成記述削除（実装と整合） |
