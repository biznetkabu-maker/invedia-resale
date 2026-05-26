"""Resale 専用スプレッドシート接続（Shopee 用 SHEET_NAME とは別冊）。"""
from __future__ import annotations

from config.settings import RESALE_SHEET_NAME
from lib.sheets import (
    clear_sheet_cache as clear_all_sheet_cache,
    ensure_worksheet as _ensure_worksheet,
    get_workbook as _get_workbook,
    write_table as _write_table,
    worksheet_dataframe as _worksheet_dataframe,
    worksheet_records as _worksheet_records,
)


def get_workbook():
    return _get_workbook(RESALE_SHEET_NAME)


def ensure_worksheet(name: str, header: list[str], *, rows: int = 500, cols: int = 16):
    return _ensure_worksheet(name, header, rows=rows, cols=cols, sheet_name=RESALE_SHEET_NAME)


def worksheet_records(name: str, *, use_cache: bool = False) -> list[dict]:
    return _worksheet_records(name, use_cache=use_cache, sheet_name=RESALE_SHEET_NAME)


def worksheet_dataframe(name: str, *, use_cache: bool = False):
    return _worksheet_dataframe(name, use_cache=use_cache, sheet_name=RESALE_SHEET_NAME)


def write_table(worksheet_name: str, header: list, rows: list[list]) -> None:
    _write_table(worksheet_name, header, rows, sheet_name=RESALE_SHEET_NAME)


def clear_sheet_cache() -> None:
    clear_all_sheet_cache()
