"""eBay OAuth 2.0（User Token / Refresh Token）。"""
from __future__ import annotations

import base64
import json
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode

import requests

from config.settings import (
    EBAY_CLIENT_ID,
    EBAY_CLIENT_SECRET,
    EBAY_RUNAME,
    EBAY_SANDBOX,
    EBAY_TOKENS_PATH,
)

EBAY_SCOPES = (
    "https://api.ebay.com/oauth/api_scope/sell.inventory",
    "https://api.ebay.com/oauth/api_scope/sell.account",
)


def _auth_base() -> str:
    return "https://auth.sandbox.ebay.com" if EBAY_SANDBOX else "https://auth.ebay.com"


def _api_base() -> str:
    return "https://api.sandbox.ebay.com" if EBAY_SANDBOX else "https://api.ebay.com"


def _basic_header() -> str:
    raw = f"{EBAY_CLIENT_ID}:{EBAY_CLIENT_SECRET}".encode()
    return base64.b64encode(raw).decode()


def validate_credentials() -> None:
    missing = [
        name
        for name, value in (
            ("EBAY_CLIENT_ID", EBAY_CLIENT_ID),
            ("EBAY_CLIENT_SECRET", EBAY_CLIENT_SECRET),
            ("EBAY_RUNAME", EBAY_RUNAME),
        )
        if not value
    ]
    if EBAY_RUNAME.lower() in ("your_runame", "placeholder"):
        missing.append("EBAY_RUNAME (Developer Portal で発行した RuName に差し替えてください)")
    if missing:
        raise RuntimeError(
            "eBay 認証が未設定です。.env に "
            + ", ".join(missing)
            + " を設定してください。"
        )


def build_authorization_url() -> str:
    validate_credentials()
    params = {
        "client_id": EBAY_CLIENT_ID,
        "response_type": "code",
        "redirect_uri": EBAY_RUNAME,
        "scope": " ".join(EBAY_SCOPES),
    }
    return f"{_auth_base()}/oauth2/authorize?{urlencode(params)}"


def _token_request(data: dict[str, str]) -> dict[str, Any]:
    validate_credentials()
    resp = requests.post(
        f"{_api_base()}/identity/v1/oauth2/token",
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Authorization": f"Basic {_basic_header()}",
        },
        data=data,
        timeout=30,
    )
    if not resp.ok:
        raise RuntimeError(f"eBay token error ({resp.status_code}): {resp.text}")
    return resp.json()


def exchange_authorization_code(code: str) -> dict[str, Any]:
    payload = _token_request(
        {
            "grant_type": "authorization_code",
            "code": code.strip(),
            "redirect_uri": EBAY_RUNAME,
        }
    )
    save_tokens(payload)
    return payload


def save_tokens(payload: dict[str, Any]) -> None:
    refresh = str(payload.get("refresh_token", "")).strip()
    if not refresh:
        raise RuntimeError("refresh_token が返りませんでした。scope を確認してください。")
    EBAY_TOKENS_PATH.parent.mkdir(parents=True, exist_ok=True)
    EBAY_TOKENS_PATH.write_text(
        json.dumps(
            {
                "refresh_token": refresh,
                "sandbox": EBAY_SANDBOX,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def load_refresh_token() -> str:
    if not EBAY_TOKENS_PATH.exists():
        raise RuntimeError(
            "eBay refresh token がありません。"
            " python scripts/ebay_auth_setup.py を実行してください。"
        )
    data = json.loads(EBAY_TOKENS_PATH.read_text(encoding="utf-8"))
    token = str(data.get("refresh_token", "")).strip()
    if not token:
        raise RuntimeError("config/ebay_tokens.json に refresh_token がありません。")
    if bool(data.get("sandbox")) != EBAY_SANDBOX:
        env_name = "Sandbox" if EBAY_SANDBOX else "Production"
        raise RuntimeError(
            f"保存済み token の環境と EBAY_SANDBOX 設定が一致しません（{env_name}）。"
            " 再度 ebay_auth_setup.py を実行してください。"
        )
    return token


def get_user_access_token() -> str:
    payload = _token_request(
        {
            "grant_type": "refresh_token",
            "refresh_token": load_refresh_token(),
            "scope": " ".join(EBAY_SCOPES),
        }
    )
    token = str(payload.get("access_token", "")).strip()
    if not token:
        raise RuntimeError("access_token を取得できませんでした。")
    return token
