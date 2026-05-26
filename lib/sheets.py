"""Google スプレッドシート接続（リトライ・バッチ書き込み）。"""
from __future__ import annotations

import time
from functools import wraps
from typing import Callable, TypeVar

import gspread
import pandas as pd
from gspread.exceptions import APIError

from config.settings import SHEET_NAME, SHEET_WRITE_CHUNK
from lib.credentials import build_credentials

T = TypeVar("T")
_workbooks: dict[str, gspread.Spreadsheet] = {}
_client: gspread.Client | None = None
_sheet_cache: dict[tuple[str, str], list[dict]] = {}


def _resolve_sheet_name(sheet_name: str | None) -> str:
    return sheet_name or SHEET_NAME


def reset_workbook_cache() -> None:
    global _workbooks, _client, _sheet_cache
    _workbooks.clear()
    _client = None
    _sheet_cache.clear()


def clear_sheet_cache() -> None:
    _sheet_cache.clear()


def with_retry(func: Callable[..., T]) -> Callable[..., T]:
    @wraps(func)
    def wrapper(*args, **kwargs) -> T:
        delay = 1.0
        last_exc: Exception | None = None
        for attempt in range(5):
            try:
                return func(*args, **kwargs)
            except APIError as exc:
                last_exc = exc
                msg = str(exc).lower()
                if "429" in msg or "quota" in msg or "rate" in msg:
                    time.sleep(delay)
                    delay *= 2
                    continue
                raise
        raise last_exc  # type: ignore[misc]

    return wrapper


def _get_client() -> gspread.Client:
    global _client
    if _client is None:
        _client = gspread.authorize(build_credentials())
    return _client


@with_retry
def list_spreadsheet_titles() -> list[str]:
    return [s.title for s in _get_client().openall()]


@with_retry
def get_workbook(sheet_name: str | None = None) -> gspread.Spreadsheet:
    target = _resolve_sheet_name(sheet_name)
    if target not in _workbooks:
        try:
            _workbooks[target] = _get_client().open(target)
        except gspread.SpreadsheetNotFound as exc:
            available = ", ".join(list_spreadsheet_titles()) or "(なし)"
            raise gspread.SpreadsheetNotFound(
                f"スプレッドシート '{target}' が見つかりません。"
                f" 利用可能: {available}"
            ) from exc
    return _workbooks[target]


@with_retry
def worksheet_records(
    name: str,
    *,
    use_cache: bool = False,
    sheet_name: str | None = None,
) -> list[dict]:
    target = _resolve_sheet_name(sheet_name)
    cache_key = (target, name)
    if use_cache and cache_key in _sheet_cache:
        return _sheet_cache[cache_key]
    records = get_workbook(target).worksheet(name).get_all_records()
    if use_cache:
        _sheet_cache[cache_key] = records
    return records


def worksheet_dataframe(
    name: str,
    *,
    use_cache: bool = False,
    sheet_name: str | None = None,
) -> pd.DataFrame:
    return pd.DataFrame(
        worksheet_records(name, use_cache=use_cache, sheet_name=sheet_name)
    ).replace("nan", "").astype(str)


@with_retry
def ensure_worksheet(
    name: str,
    header: list[str],
    *,
    rows: int = 500,
    cols: int = 16,
    sheet_name: str | None = None,
) -> gspread.Worksheet:
    wb = get_workbook(sheet_name)
    try:
        return wb.worksheet(name)
    except gspread.WorksheetNotFound:
        ws = wb.add_worksheet(title=name, rows=rows, cols=cols)
        ws.update(range_name="A1", values=[header])
        return ws


@with_retry
def _update_chunked(ws: gspread.Worksheet, values: list[list]) -> None:
    if not values:
        return
    header = values[0]
    rows = values[1:]
    ws.update(range_name="A1", values=[header])
    for i in range(0, len(rows), SHEET_WRITE_CHUNK):
        chunk = rows[i : i + SHEET_WRITE_CHUNK]
        start_row = i + 2
        ws.update(range_name=f"A{start_row}", values=chunk)


@with_retry
def write_table(
    worksheet_name: str,
    header: list,
    rows: list[list],
    *,
    sheet_name: str | None = None,
) -> None:
    target = _resolve_sheet_name(sheet_name)
    ws = ensure_worksheet(
        worksheet_name,
        header,
        cols=max(len(header), 16),
        sheet_name=target,
    )
    ws.clear()
    if rows:
        _update_chunked(ws, [header] + rows)
    cache_key = (target, worksheet_name)
    if cache_key in _sheet_cache:
        del _sheet_cache[cache_key]


@with_retry
def copy_sheet_data(source: str, dest: str, *, sheet_name: str | None = None) -> None:
    """source の内容を dest にコピー（バックアップ用）。"""
    values = get_workbook(sheet_name).worksheet(source).get_all_values()
    if not values:
        return
    header = values[0]
    dest_ws = ensure_worksheet(dest, header, rows=max(len(values) + 1, 50), sheet_name=sheet_name)
    dest_ws.clear()
    _update_chunked(dest_ws, values)


def clear_worksheet_table(name: str, header: list[str]) -> None:
    write_table(name, header, [])


@with_retry
def load_config() -> dict[str, float]:
    data = get_workbook().worksheet("Config").get_all_values()
    conf: dict[str, float] = {}
    for row in data:
        if len(row) < 2:
            continue
        key, val = row[0], str(row[1]).strip()
        if val.replace(".", "", 1).isdigit():
            conf[key] = float(val)
    return conf
