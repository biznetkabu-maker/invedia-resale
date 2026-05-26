"""Google サービスアカウント認証（単一入口）。"""
from __future__ import annotations

from google.oauth2.service_account import Credentials

from config.settings import get_service_account_info

_SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def build_credentials() -> Credentials:
    return Credentials.from_service_account_info(get_service_account_info(), scopes=_SCOPES)
