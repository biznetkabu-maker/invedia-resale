"""相場価格の外れ値除去（IQR）。"""
from __future__ import annotations

import statistics


def filter_price_outliers(
    prices: list[int],
    *,
    iqr_multiplier: float = 1.5,
    min_samples: int = 4,
) -> list[int]:
    """
    IQR 法で外れ値を除去。サンプル不足または multiplier<=0 ならそのまま返す。
    """
    if iqr_multiplier <= 0 or len(prices) < min_samples:
        return list(prices)

    sorted_prices = sorted(prices)
    q1 = statistics.quantiles(sorted_prices, n=4)[0]
    q3 = statistics.quantiles(sorted_prices, n=4)[2]
    iqr = q3 - q1
    if iqr <= 0:
        return list(prices)

    lower = q1 - iqr_multiplier * iqr
    upper = q3 + iqr_multiplier * iqr
    filtered = [p for p in prices if lower <= p <= upper]
    return filtered if len(filtered) >= 2 else list(prices)
