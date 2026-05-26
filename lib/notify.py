"""Webhook / Discord 通知（任意）。"""
from __future__ import annotations

import json
import logging
import os
from urllib import request

logger = logging.getLogger("invedia")


def notify(title: str, message: str, *, level: str = "info") -> bool:
    url = os.environ.get("NOTIFY_WEBHOOK_URL", "").strip()
    if not url:
        logger.info("notify skipped (NOTIFY_WEBHOOK_URL unset): %s — %s", title, message)
        return False

    payload: dict
    if "discord.com/api/webhooks" in url:
        payload = {"content": f"**{title}**\n{message}"[:1900]}
    else:
        payload = {"title": title, "message": message, "level": level}

    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=15) as resp:
            return 200 <= resp.status < 300
    except OSError as exc:
        logger.warning("notify failed: %s", exc)
        return False
