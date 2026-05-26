"""パイプライン共通 CLI（dry-run / 部分実行）。"""
from __future__ import annotations

import argparse
import os


def add_pipeline_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="シート・ファイルへ書き込まず件数のみ表示",
    )
    parser.add_argument(
        "--partial-queries",
        default="",
        help="部分実行する Search_Query（セミコロン区切り）",
    )


def parse_pipeline_args(description: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=description)
    add_pipeline_args(parser)
    return parser.parse_args()


def partial_queries_from_args(args: argparse.Namespace) -> list[str] | None:
    raw = (getattr(args, "partial_queries", None) or "").strip()
    if not raw:
        env = os.environ.get("PARTIAL_QUERIES", "").strip()
        raw = env
    if not raw:
        return None
    return [q.strip() for q in raw.replace("\n", ";").split(";") if q.strip()]
