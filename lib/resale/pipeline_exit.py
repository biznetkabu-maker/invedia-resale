"""Resale パイプライン用 exit code ヘルパー。"""
from __future__ import annotations

import sys


def pipeline_exit(*, errors: int = 0, fatal: bool = False) -> None:
    """errors > 0 または fatal のとき exit 1。"""
    if fatal or errors > 0:
        sys.exit(1)
    sys.exit(0)
