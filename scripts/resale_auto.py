"""Resale 完全自動化（人のみ工程以外）。"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.console import setup_stdout  # noqa: E402

setup_stdout()

from lib.cli import parse_pipeline_args  # noqa: E402
from lib.logging_setup import setup_logging  # noqa: E402
from lib.notify import notify  # noqa: E402

setup_logging("resale_auto")

SCRIPTS_DIR = Path(__file__).resolve().parent
STEPS = (
    "resale_import_urls.py",
    "resale_research.py",
    "resale_prepare_images.py",
    "resale_intake.py",
    "resale_sync_sold.py",
    "resale_circulate.py",
    "resale_list.py",
)


def main() -> None:
    args = parse_pipeline_args("Resale FULL AUTO")
    print(f"\n{'=' * 60}\n🤖 Resale FULL AUTO（Intake 入力後）\n{'=' * 60}")
    print("  ※ 相場スキャン [S] は別実行（週1推奨）")

    extra = ["--dry-run"] if args.dry_run else []
    python = sys.executable

    for step in STEPS:
        print(f"\n--- {step} ---")
        result = subprocess.run([python, str(SCRIPTS_DIR / step), *extra], check=False)
        if result.returncode != 0:
            notify("Resale AUTO 失敗", f"{step} exit={result.returncode}")
            print(f"❌ {step} が失敗しました (exit={result.returncode})")
            sys.exit(1)

    notify("Resale AUTO 完了", "全ステップ成功")
    print("\n✅ Resale FULL AUTO 完了")


if __name__ == "__main__":
    main()
