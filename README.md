# Invedia Resale

中古転売 7 ステップ FULL AUTO パイプライン（Google スプレッドシート連携）。

**仕様書:** [docs/resale_仕様書.md](docs/resale_仕様書.md)  
**取扱説明書:** [docs/resale_取扱説明書.md](docs/resale_取扱説明書.md)  
**仕入れ目視基準:** [docs/仕入れ候補_目視発見基準.md](docs/仕入れ候補_目視発見基準.md)

## 使い方

```bash
pip install -e ".[dev]"
pytest
```

- 認証: `config/credentials.json` **または** `.env` の `GOOGLE_SERVICE_ACCOUNT_JSON`
- シート名: `config/resale_sheet_name.txt` または `INVIDIA_RESALE_SHEET_NAME`

**入口（bat）:** `invedia_resale.bat`

| 日常操作 |
|----------|
| **[0]** FULL AUTO（7ステップ一括） |
| **[9]** Status |

## ワークフロー

```
URL取込 → 相場取得 → 分類 → 利益計算 → 出品 → 循環 → 売却同期
```

4 店舗ルーティン: BOOKOFF / トレファク / TFK / ワットマン

## フォルダ構成

```
invedia-resale/
├── invedia_resale.bat    # 入口
├── config/               # 設定
├── lib/                  # 共通ロジック
│   ├── resale/           # Resale 専用
│   └── markets/          # メルカリ・ラクマ・eBay
├── scripts/              # resale_*
├── tests/                # pytest
└── docs/
```

## テスト

```bash
pytest -q
```
