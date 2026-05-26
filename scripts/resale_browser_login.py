"""メルカリ/ラクマ ブラウザログイン（セッション保存）。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.console import setup_stdout  # noqa: E402

setup_stdout()

from lib.resale.browser_listing import save_login_session  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Resale browser login")
    parser.add_argument("--platform", choices=["mercari", "rakuma"], required=True)
    args = parser.parse_args()
    save_login_session(args.platform)
    print(f"✅ {args.platform} セッション保存完了")


if __name__ == "__main__":
    main()
