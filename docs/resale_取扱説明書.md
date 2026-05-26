# Invedia Resale 取扱説明書

**版:** 1.5  
**対象:** 中古転売パイプライン（eBay / メルカリ / ラクマ）  
**最終更新:** 2026年5月（週4店・SKU 形式統一）

技術仕様は [resale_仕様書.md](./resale_仕様書.md)、仕入れ現場の判断基準は [仕入れ候補_目視発見基準.md](./仕入れ候補_目視発見基準.md) を参照。

---

## 目次

1. [このパイプラインについて](#1-このパイプラインについて)
2. [初回セットアップ](#2-初回セットアップ)
3. [日常の運用フロー](#3-日常の運用フロー)
4. [メニュー操作（invedia_resale.bat）](#4-メニュー操作invedia_resalebat)
5. [スプレッドシートの使い方](#5-スプレッドシートの使い方)
6. [各ステップの詳細](#6-各ステップの詳細)
7. [出品モード（CSV / Browser）](#7-出品モードcsv--browser)
8. [30日循環ルール](#8-30日循環ルール)
9. [通知の設定](#9-通知の設定)
10. [トラブルシューティング](#10-トラブルシューティング)
11. [付録：コマンド一覧](#11-付録コマンド一覧)

---

## 1. このパイプラインについて

### 1.1 何を自動化するか

| 工程 | 自動/手動 |
|------|-----------|
| 仕入れ候補の**目視発見** | **人** |
| URL 取込・相場取得・分類・利益計算 | 自動 |
| 真贋・状態の**最終判断** | **人** |
| 商品**撮影** | **人** |
| 画像準備・出品・30日循環 | 自動 |
| **発送・梱包** | **人** |

### 1.2 処理の流れ

```
① 目視で仕入れ候補を見つける
② Resale_Intake に入力（または URL のみ）
③ [0] FULL AUTO または個別ステップ実行
④ Decision=Go の商品を撮影 → 画像を data/resale_images/ に配置
⑤ 再度 list 実行（または FULL AUTO）
⑥ 売れたら sync_sold → 他 PF delist 確認 → 発送
```

---

## 2. 初回セットアップ

### 2.1 パッケージインストール

```powershell
cd C:\Invedia\invedia-automation
pip install -e ".[dev]"
playwright install
```

### 2.2 環境変数（.env）

`.env.example` をコピーして `.env` を作成。Resale 関連の最低限:

```env
# Google / DeepL（Shopee パイプラインと共通）
DEEPL_AUTH_KEY=...
# INVIDIA_SHEET_NAME=Invedia.engine

# eBay（Resale 出品）
EBAY_CLIENT_ID=...
EBAY_CLIENT_SECRET=...
EBAY_SANDBOX=1
EBAY_PAYMENT_POLICY_ID=...
EBAY_RETURN_POLICY_ID=...
EBAY_FULFILLMENT_POLICY_ID=...

# Resale 自動化（任意）
NOTIFY_WEBHOOK_URL=https://discord.com/api/webhooks/...
MERCARI_LIST_MODE=csv
RAKUMA_LIST_MODE=csv
RESALE_IMAGE_BASE_URL=https://your-cdn.example.com/listing_images
```

### 2.3 Google スプレッドシート

1. **Shopee 用** と **Resale 用** は別冊を推奨（既定: `Invedia.engine` / `Invedia.resale`）
2. 各スプレッドシートをサービスアカウントに**編集者**で共有
3. 名前は Google 上のタイトルと完全一致させる
   - Shopee: `config/sheet_name.txt` または `INVIDIA_SHEET_NAME`
   - Resale: `config/resale_sheet_name.txt` または `INVIDIA_RESALE_SHEET_NAME`
4. 初回実行時に各タブが自動作成される
5. 接続確認: `python scripts/list_spreadsheets.py` / `python scripts/verify_resale_pipeline.py`

### 2.4 eBay OAuth（初回のみ）

```powershell
python scripts/ebay_auth_setup.py
```

Sandbox で動作確認後、`EBAY_SANDBOX=0` に切り替え。

### 2.5 メルカリ/ラクマ Browser 出品（任意）

CSV モードの代わりに Playwright で自動出品する場合:

```powershell
# .env
MERCARI_LIST_MODE=browser
RAKUMA_LIST_MODE=browser
BROWSER_HEADLESS=1

# 初回ログイン（セッション保存）
python scripts/resale_browser_login.py --platform mercari
python scripts/resale_browser_login.py --platform rakuma
```

---

## 3. 日常の運用フロー

### 3.1 標準フロー（推奨）

| 順 | 作業 | 担当 |
|----|------|------|
| 1 | 店舗・フリマで仕入れ候補を発見 | 人 |
| 2 | `Resale_Intake` に SKU・タイトル・仕入れ値・状態・URL を入力 | 人 |
| 3 | `invedia_resale.bat` → **[0] FULL AUTO** | 自動 |
| 4 | `Resale_Inventory` で Decision / Buy_Grade を確認 | 人 |
| 5 | Go 商品を仕入れ → 撮影 → 画像を `data/resale_images/{SKU}/` に保存 | 人 |
| 6 | `Resale_Inventory` の `Image_URLs` を更新（または RESALE_IMAGE_BASE_URL 設定） | 人 |
| 7 | **[7] Resale List** で出品 | 自動 |
| 8 | 週1回 **[8] Circulate** + **[M] Sync Sold** | 自動 |

### 3.2 定期実行（任意）

タスクスケジューラに `run_resale_scheduled.bat` を登録（例: 毎朝 7:00）。

```
import → research → images → intake → sync_sold → circulate → list
（相場スキャン [S] は週1で別実行）
```

### 3.3 所要時間の目安

| ステップ | 目安 |
|----------|------|
| scan_deals | 1〜3分（ウォッチリスト件数依存） |
| import_urls | 数秒〜1分 |
| research | **最長**（10件で 5〜10分） |
| intake | 数秒 |
| list（eBay） | 1件あたり 2〜5秒 |
| list（browser） | 1件あたり 30〜60秒 |

---

## 4. メニュー操作（invedia_resale.bat）

**入口:** `invedia_resale.bat` をダブルクリック。日常は **[0] FULL AUTO** のみで足ります。

### 日常で使うキー

| キー | 内容 |
|------|------|
| **0** | **FULL AUTO**（Intake 後: import → research → intake → list 等 **7ステップ**） |
| **9** | 在庫・判定の状態確認 |
| **7** | 出品（Go かつ pending のみ） |
| **8** | 30日循環 |
| **M** | 売却同期 |

### たまに使うキー

| キー | 内容 |
|------|------|
| **6** | 相場取得 + intake（FULL AUTO の一部だけ） |
| **6b** | intake のみ |
| **S** | ウォッチリスト相場スキャン（**週1推奨・FULL AUTO 外**） |
| **V** | Resale シート接続確認 |
| **L** | スプレッドシート一覧 |

初回設定・Browser 出品などは `python scripts/...` を直接実行（取扱説明書 2.4–2.5 参照）。

### dry-run

書き込みせず件数だけ確認:

```powershell
python scripts/resale_intake.py --dry-run
python scripts/resale_list.py --dry-run
```

---

## 5. スプレッドシートの使い方

### 5.1 Resale_Intake（仕入れ入力）

仕入れ**前**または**直後**に入力する。

**入力例:**

| SKU | Title_JP | Brand_Hint | Condition | Cost_JPY | Source_URL |
|-----|----------|------------|-----------|----------|------------|
| R-BK-001 | COACH ショルダーバッグ 美品 | COACH | B | 4800 | https://jp.mercari.com/item/... |

SKU は `R-{店コード}-{連番}`（例: BOOKOFF=`BK`、トレファク東戸塚=`TF`）。詳細は [仕入れ候補_目視発見基準.md](./仕入れ候補_目視発見基準.md) §5.4・§6。

**ポイント:**

- `Cost_JPY` は必須（店舗値段＋送料等を含む）
- `Source_URL` があれば **[U]** でタイトル自動補完
- `Market_Price_JPY` は空でも可（**6** research で取得）

### 5.2 Resale_Inventory（在庫管理）

intake 後に自動生成。**人が確認・編集する列:**

| 列 | いつ触るか |
|----|-----------|
| Decision | Go 以外で仕入れた場合 → 手動で Go に変更可 |
| Decision_Lock | 手動確定後 **Y** を入力（intake 再実行でも Decision 固定） |
| Image_URLs | 撮影後に HTTPS URL を入力（CSV 出品の画像列に反映） |
| Status | CSV 手動アップロード後 `listed_mercari` 等に変更 |
| Notes | 傷・付属品メモ。**要delist: …** が付いたら手動で他 PF の出品を削除 |
| Cost_JPY | 仕入れ後に実績値で修正 |

**触らない方がよい列:** Classification, Primary_Channel, Expected_Profit_JPY（再 intake で更新）

### 5.3 判定の読み方

| Buy_Grade | 意味 | 行动 |
|-----------|------|------|
| **A** | 仕入れ推奨 | そのまま仕入れ可（状態・真贋は目視確認） |
| **B** | 要確認 | 写真・同様売約・傷を再確認してから |
| **C** | 見送り | 原則スキップ |

| Decision | 意味 |
|----------|------|
| **Go** | 出品して利益が取れる |
| **Review** | 薄利。値下げ交渉 or 見送り判断 |
| **Skip** | 赤字または利益不足 |

---

## 6. 各ステップの詳細

### 6.1 Scan Deals（S）

`config/resale_watchlist.json` のキーワードごとに相場をチェックし、結果を **`Resale_Deal_Scan`** シートに保存（実行のたび全件置換）。

```json
{
  "keywords": [
    {"keyword": "PRADA バッグ 美品", "condition": "A", "channel": "mercari", "target_cost_jpy": 30000}
  ]
}
```

個別商品の発見ではなく、**市場が今仕入れ向きか**の定期チェック用。`Note=仕入れ余地あり` の行を重点確認。

### 6.2 Import URLs（U）

`Resale_Intake` の `Source_URL` から og:title・価格を取得。メルカリ・ヤフオク・ラクマ URL に対応。

### 6.3 Research（6 の前半）

各 Intake 行のタイトルで **メルカリ売り切れ相場** を取得。

- `Market_Price_JPY` = 売り切れ価格の中央値（**IQR 外れ値除去後**）
- `Listing_Samples` = 取得件数（最大 30件/ページ）
- 取得失敗時 → `Market_Price_JPY` を手入力、または `Source_URL` + **[U]** でヒント取得（`Cost_JPY` は自動填入しない）

外れ値設定: `config/mercari_scrape.json` の `outlier_iqr_multiplier`（既定 1.5、0 で無効）

### 6.4 CSV 出品モード

メルカリ/ラクマ CSV 出力後は `csv_exported_*` ステータス。手動アップロード完了後、シートで `listed_*` に変更してください。

### 6.5 Prepare Images（I）

`data/resale_images/{SKU}/` 内の画像をリサイズ（最大辺 1600px 既定）。`RESALE_IMAGE_BASE_URL` 設定時は公開 URL を `Image_URLs` に書き込み。

### 6.6 Intake（6 の後半 / 6b）

分類 → チャネル → 価格 → 利益 → 仕入れスコア → `Resale_Inventory` 同期。

**保護:** 既に `listed_*` / `sold` の行は上書きしない。

### 6.7 Sync Sold（M）

- eBay: 直近注文 API から SKU を sold に更新
- 手動: `Resale_Sold` シート（SKU, Sold_Channel, Sold_At）に入力して同期
- **売却確定時:** 他チャネルの出品を自動停止
  - eBay → API で withdraw（`Ebay_Listing_ID` クリア）
  - メルカリ / ラクマ → `Notes` に「要delist: …」を追記（**手動削除が必要**）

ミラー出品中に売れた場合、Notes と通知を確認して国内 PF の出品を止めてください。

### 6.8 Circulate（8）

- eBay 30日未売 → メルカリへ（eBay 出品停止）
- メルカリ 30日未売 → ラクマへ
- ラクマ 60日未売 → 値下げ
- 3回移動 → LIQUIDATE（損益分岐点価格）

### 6.9 List（7）

`Status=pending` かつ `Decision=Go` の行をチャネル別に出品。

- eBay: API 自動
- メルカリ出品成功 → ラクマ自動ミラー（同一実行内）

---

## 7. 出品モード（CSV / Browser）

### CSV モード（既定・安全）

```env
MERCARI_LIST_MODE=csv
RAKUMA_LIST_MODE=csv
```

`output_csv/mercari_export_YYYYMMDD.csv` を生成。メルカリ/ラクマの一括出品ツールまたは手動でアップロード。

### Browser モード（完全自動）

```env
MERCARI_LIST_MODE=browser
MERCARI_AUTO_SUBMIT=0
```

- `MERCARI_AUTO_SUBMIT=0`: 確認画面まで自動、公開は手動
- `MERCARI_AUTO_SUBMIT=1`: 公開まで自動（非推奨: UI 変更で壊れやすい）

---

## 8. 30日循環ルール

| 段階 | チャネル | 日数 | 次のアクション |
|------|----------|------|----------------|
| 1 | eBay | 30日 | メルカリへ移動 |
| 2 | メルカリ | 30日 | ラクマへミラー |
| 3 | ラクマ | 60日 | 10% 値下げ |
| 4 | ラクマ | 再60日+ | 20% 最終値下げ |
| 5 | 任意 | Move≥3 | 損益分岐点で LIQUIDATE |

**赤字防止:** 値下げ・移動後も `min_viable_list_price`（損益分岐点）を下回らないよう clamp。

---

## 9. 通知の設定

Discord Webhook 例:

1. Discord サーバー → チャンネル設定 → 連携サービス → Webhook
2. URL を `.env` の `NOTIFY_WEBHOOK_URL` に設定

通知タイミング:

- FULL AUTO 完了 / 失敗
- 出品完了（件数）
- 循環実行（移動・値下げ件数）
- 売却 delist（eBay 停止 / 要手動 delist 通知）

---

## 10. トラブルシューティング

| 症状 | 対処 |
|------|------|
| Intake が空 | `Resale_Intake` に行を追加 |
| 相場が 0 | research を実行、または手動で `Market_Price_JPY` 入力 |
| eBay 出品失敗 | OAuth トークン・Policy ID を確認（**P** でポリシー確認） |
| メルカリ browser 失敗 | `resale_browser_login.py` で再ログイン |
| listed なのに再出品される | `Status` / `Decision` を確認。Skip は出品対象外 |
| 循環しない | `Listed_At` 日付形式（YYYY-MM-DD）を確認 |
| 画像が eBay に載らない | `Image_URLs` が HTTPS 公開 URL か確認 |
| sold 後も他 PF に残る | **[M]** 実行後 `Notes` の「要delist」を確認し手動削除 |
| 相場が極端にずれる | `mercari_scrape.json` の `outlier_iqr_multiplier` を調整 |

### テスト実行

```powershell
pytest tests/test_resale.py tests/test_mercari_sold_scraper.py -q
```

---

## 11. 付録：コマンド一覧

```powershell
cd C:\Invedia\invedia-automation

python scripts/resale_auto.py              # FULL AUTO
python scripts/resale_scan_deals.py        # 相場スキャン
python scripts/resale_import_urls.py       # URL 取込
python scripts/resale_research.py          # 相場リサーチ
python scripts/resale_prepare_images.py    # 画像準備
python scripts/resale_intake.py            # 分類・利益
python scripts/resale_sync_sold.py         # 売却同期
python scripts/resale_circulate.py         # 30日循環
python scripts/resale_list.py              # 出品
python scripts/resale_list.py --channel ebay   # eBay のみ
python scripts/resale_status.py            # 状態表示
python scripts/resale_browser_login.py --platform mercari
```

---

## 改訂履歴

| 版 | 日付 | 内容 |
|----|------|------|
| 1.0 | 2026-05 | 初版（FULL AUTO・Browser 出品・通知） |
| 1.1 | 2026-05 | Phase C: 売却 delist、Resale_Deal_Scan、IQR 外れ値除去 |
| 1.2 | 2026-05 | Resale 専用スプレッドシート（`Invedia.resale`） |
| 1.3 | 2026-05 | bat 2本化・メニュー簡素化（ランチャー廃止） |
| 1.4 | 2026-05 | FULL AUTO から scan_deals 除外（週1は [S]） |
| 1.5 | 2026-05 | Intake SKU 例を店コード形式に更新、仕入れ先4店へリンク |
