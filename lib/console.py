"""Windows コンソールで UTF-8 / 絵文字を表示可能にする。"""
from __future__ import annotations

import sys


def setup_stdout() -> None:
    if sys.platform != "win32":
        return
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except Exception:
                pass
