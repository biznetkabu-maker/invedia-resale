"""ファイル + コンソールログ。"""
from __future__ import annotations

import logging
from pathlib import Path

from config.settings import LOG_DIR

_LOG_CONFIGURED = False


def setup_logging(step_name: str = "invedia") -> logging.Logger:
    global _LOG_CONFIGURED
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("invedia")
    if _LOG_CONFIGURED:
        return logger

    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

    fh = logging.FileHandler(LOG_DIR / f"{step_name}.log", encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    _LOG_CONFIGURED = True
    return logger
