"""Trailing-12 baseline with seasonality + recommended trend."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from statistics import mean
from typing import Any


def _dec(v: Any) -> Decimal:
    return Decimal(str(v or 0))


def complete_months(months: list[str], as_of: date | None = None) -> list[str]:
    """Drop the unfinished current calendar month from a YYYY-MM list."""
    as_of = as_of or date.today()
    cutoff = as_of.strftime("%Y-%m")
    return [m for m in months if m < cutoff]


def _exclude_sparse_months(
    observed: list[tuple[str, float]],
) -> list[tuple[str, float]]:
    """
    Drop months that look like incomplete coverage (e.g. checking-only history
    before credit cards were linked). Keep chart actuals intact; only baselines
    ignore these months.
    """
    if len(observed) < 4:
        return observed
    # Prefer recent months for the coverage bar
    recent = [v for _, v in observed[-6:]]
    median = sorted(recent)[len(recent) // 2]
    if median <= 0:
        return observed
    floor = median * 0.4
    filtered = [(m, v) for m, v in observed if v >= floor]
    # Need at least 2 months left; otherwise keep original
    return filtered if len(filtered) >= 2 else observed


def trailing_stats(
    monthly: dict[str, float | Decimal],
    months: list[str],
    *,
    exclude_sparse: bool = False,
) -> dict[str, Any]:
    """
    Compute trailing-12 monthly average, seasonality, and recommended annual trend.

    Average is always total ÷ 12 (or ÷ window length), including $0 months, so
    irregular inflows (Venmo some months only) are not inflated. Incomplete
    current calendar month is always dropped first.
    """
    months = complete_months(months)
    window = months[-12:] if len(months) >= 12 else months
    if not window:
        return {
            "trailing_avg": 0.0,
            "seasonality": {str(i): 1.0 for i in range(1, 13)},
            "recommended_trend_annual": 0.0,
            "months_used": 0,
            "window_months": window,
        }

    values = [float(_dec(monthly.get(m, 0))) for m in window]
    pairs = list(zip(window, values))
    if exclude_sparse:
        positive = [(m, v) for m, v in pairs if v > 0]
        positive = _exclude_sparse_months(positive)
        if positive:
            avg = mean(v for _, v in positive)
            months_used = len(positive)
            season_pairs = positive
        else:
            avg = 0.0
            months_used = 0
            season_pairs = []
    else:
        avg = sum(values) / len(values)
        months_used = len(window)
        season_pairs = [(m, v) for m, v in pairs if v > 0]

    if avg <= 1e-9 or not season_pairs:
        return {
            "trailing_avg": float(avg),
            "seasonality": {str(i): 1.0 for i in range(1, 13)},
            "recommended_trend_annual": 0.0,
            "months_used": months_used,
            "window_months": window,
        }

    by_cal: dict[int, list[float]] = {i: [] for i in range(1, 13)}
    for m, v in season_pairs:
        by_cal[int(m.split("-")[1])].append(v)

    seasonality: dict[str, float] = {}
    for i in range(1, 13):
        samples = by_cal[i]
        if len(samples) >= 2:
            seasonality[str(i)] = max(0.7, min(1.35, mean(samples) / avg))
        else:
            seasonality[str(i)] = 1.0

    recommended = 0.0
    if len(season_pairs) >= 3:
        pos = {m: i for i, m in enumerate(window)}
        indexed = [(pos[m], v) for m, v in season_pairs if m in pos]
        xs = [i for i, _ in indexed]
        ys = [y for _, y in indexed]
        xbar = mean(xs)
        ybar = mean(ys)
        num = sum((x - xbar) * (y - ybar) for x, y in zip(xs, ys))
        den = sum((x - xbar) ** 2 for x in xs) or 1.0
        slope_per_month = num / den
        recommended = max(-0.15, min(0.15, (slope_per_month * 12.0) / avg))

    return {
        "trailing_avg": float(avg),
        "seasonality": seasonality,
        "recommended_trend_annual": float(recommended),
        "months_used": months_used,
        "window_months": window,
    }


def project_month_amount(
    trailing_avg: float,
    seasonality: dict[str, float],
    trend_annual: float,
    year_month: str,
    months_from_origin: int,
) -> float:
    cal = str(int(year_month.split("-")[1]))
    seasonal = float(seasonality.get(cal, 1.0) or 1.0)
    years = months_from_origin / 12.0
    growth = (1.0 + float(trend_annual)) ** years
    return float(trailing_avg) * seasonal * growth
