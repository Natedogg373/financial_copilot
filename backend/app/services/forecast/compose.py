"""Compose actuals + baseline forecast + user insertions into chart series."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from app.extensions import db
from app.models import CategoryAssumption, PlanInsertion
from app.services.forecast.baseline import project_month_amount, trailing_stats
from app.services.forecast.series import _add_months, _month_start, build_monthly_flows


def _ym(d: date) -> str:
    return d.strftime("%Y-%m")


def build_assumptions_view(user_id: int) -> list[dict[str, Any]]:
    """
    Spend categories: recommended avg = holistic 24mo total × card-era split %.
    Income categories: trailing stats from depository income (full history).
    Seasonality / trend for spend come from the holistic total series.
    """
    flows = build_monthly_flows(user_id, history_months=24)
    months = flows["months"]
    overrides = {
        a.category_key: a
        for a in CategoryAssumption.query.filter_by(user_id=user_id).all()
    }

    total_spend_stats = trailing_stats(flows["spend_monthly"], months, exclude_sparse=True)
    total_avg = float(total_spend_stats["trailing_avg"])
    split_pct: dict[str, float] = flows.get("split_pct") or {}

    rows = []
    for key, monthly in sorted(flows["by_category"].items(), key=lambda kv: kv[0]):
        meta = flows["meta"].get(key, {"label": key, "flow_type": "other"})
        flow_type = meta["flow_type"]
        ov = overrides.get(key)

        if flow_type == "spend":
            share = float(split_pct.get(key, 0.0))
            recommended_avg = total_avg * share
            stats = {
                "trailing_avg": recommended_avg,
                "seasonality": total_spend_stats["seasonality"],
                "recommended_trend_annual": total_spend_stats["recommended_trend_annual"],
                "months_used": total_spend_stats["months_used"],
            }
        else:
            share = None
            stats = trailing_stats(monthly, months)

        rows.append(
            {
                "category_key": key,
                "label": (ov.label if ov else meta["label"]),
                "flow_type": flow_type,
                "trailing_avg": float(ov.trailing_avg_override)
                if ov and ov.trailing_avg_override is not None
                else stats["trailing_avg"],
                "trailing_avg_recommended": stats["trailing_avg"],
                "trend_annual": float(ov.trend_annual_override)
                if ov and ov.trend_annual_override is not None
                else stats["recommended_trend_annual"],
                "trend_annual_recommended": stats["recommended_trend_annual"],
                "seasonality": ov.seasonality_override
                if ov and ov.seasonality_override
                else stats["seasonality"],
                "seasonality_recommended": stats["seasonality"],
                "split_pct": share,
                "has_overrides": bool(
                    ov
                    and (
                        ov.trailing_avg_override is not None
                        or ov.trend_annual_override is not None
                        or ov.seasonality_override is not None
                    )
                ),
                "enabled": ov.enabled if ov else True,
                "months_used": stats["months_used"],
            }
        )

    # Ensure every split category appears even if somehow missing from by_category
    present = {r["category_key"] for r in rows}
    for key, share in sorted(split_pct.items()):
        if key in present:
            continue
        label = flows["meta"].get(key, {}).get("label") or key
        recommended_avg = total_avg * float(share)
        ov = overrides.get(key)
        rows.append(
            {
                "category_key": key,
                "label": (ov.label if ov else label),
                "flow_type": "spend",
                "trailing_avg": float(ov.trailing_avg_override)
                if ov and ov.trailing_avg_override is not None
                else recommended_avg,
                "trailing_avg_recommended": recommended_avg,
                "trend_annual": float(ov.trend_annual_override)
                if ov and ov.trend_annual_override is not None
                else total_spend_stats["recommended_trend_annual"],
                "trend_annual_recommended": total_spend_stats["recommended_trend_annual"],
                "seasonality": ov.seasonality_override
                if ov and ov.seasonality_override
                else total_spend_stats["seasonality"],
                "seasonality_recommended": total_spend_stats["seasonality"],
                "split_pct": float(share),
                "has_overrides": bool(ov and ov.trailing_avg_override is not None),
                "enabled": ov.enabled if ov else True,
                "months_used": total_spend_stats["months_used"],
            }
        )

    rows.sort(key=lambda r: (r["flow_type"], r["category_key"]))
    return rows


def compose_forecast(
    user_id: int,
    mode: str = "spend",
    history_months: int = 24,
    horizon_years: int = 5,
) -> dict[str, Any]:
    """
    mode: spend | income | liquid | retirement
    Returns points with actual and/or forecast values by month.
    """
    flows = build_monthly_flows(user_id, history_months=history_months)
    months_hist = flows["months"]
    assumptions = {r["category_key"]: r for r in build_assumptions_view(user_id)}
    insertions = PlanInsertion.query.filter_by(user_id=user_id).order_by(PlanInsertion.start_date).all()

    today = date.today()
    origin = _month_start(today)
    horizon_months = max(1, int(horizon_years) * 12)
    current_ym = _ym(today)

    start_liquid = float(flows["starting_liquid"])
    start_retirement = float(flows["starting_retirement"])
    brokerage = float(flows.get("starting_brokerage_liquid") or 0)
    cash_liquid = max(0.0, start_liquid - brokerage)

    actual_points = []
    if mode in {"liquid", "retirement"}:
        series = flows["liquid_monthly"] if mode == "liquid" else flows["retirement_monthly"]
        for ym in months_hist:
            if ym > current_ym:
                continue
            val = series.get(ym)
            if val is None:
                continue
            # Current month: bridge actual + forecast so the dashed line connects
            if ym == current_ym:
                actual_points.append({"year_month": ym, "actual": float(val), "forecast": float(val)})
            else:
                actual_points.append({"year_month": ym, "actual": float(val), "forecast": None})
        if not actual_points:
            bal = start_liquid if mode == "liquid" else start_retirement
            actual_points = [{"year_month": current_ym, "actual": bal, "forecast": bal}]
    else:
        for ym in months_hist:
            if ym >= current_ym:
                continue
            series = flows["spend_monthly"] if mode == "spend" else flows["income_monthly"]
            if ym not in series:
                val = None
            else:
                val = float(series[ym])
            actual_points.append({"year_month": ym, "actual": val, "forecast": None})

    # Future months
    future_points = []
    liquid = start_liquid
    retirement = start_retirement

    for i in range(1, horizon_months + 1):
        d = _add_months(origin, i)
        ym = _ym(d)
        month_spend = 0.0
        month_income = 0.0

        for key, row in assumptions.items():
            if not row.get("enabled", True):
                continue
            if key.startswith("channel:"):
                continue
            amt = project_month_amount(
                row["trailing_avg"],
                row["seasonality"],
                row["trend_annual"],
                ym,
                i,
            )
            if row["flow_type"] == "spend":
                month_spend += amt
            elif row["flow_type"] == "income":
                month_income += amt

        for ins in insertions:
            if d < _month_start(ins.start_date):
                continue
            if ins.end_date and d > _month_start(ins.end_date):
                continue
            amt = float(ins.amount)
            if ins.amount_mode == "one_time" and _ym(ins.start_date) != ym:
                continue
            if ins.flow_type == "income":
                month_income += amt
            elif ins.flow_type == "contribution":
                # Explicit contribution: cash → retirement (also shrinks liquid)
                move = min(amt, cash_liquid) if cash_liquid > 0 else amt
                cash_liquid -= move
                retirement += amt
            else:
                month_spend += amt

        # Cash absorbs income − spend. Brokerage transfers are not spend (net 0 in liquid).
        cash_liquid = cash_liquid + month_income - month_spend
        # Mild market growth on brokerage + retirement (~6% annual)
        brokerage = brokerage * (1.0 + 0.005)
        retirement = retirement * (1.0 + 0.005)
        liquid = cash_liquid + brokerage

        if mode == "spend":
            forecast_val = month_spend
        elif mode == "income":
            forecast_val = month_income
        elif mode == "liquid":
            forecast_val = liquid
        else:
            forecast_val = retirement

        future_points.append({"year_month": ym, "actual": None, "forecast": forecast_val})

    spend_baseline = sum(
        float(r["trailing_avg"])
        for r in assumptions.values()
        if r.get("flow_type") == "spend" and r.get("enabled", True) and not r["category_key"].startswith("channel:")
    )
    income_baseline = sum(
        float(r["trailing_avg"])
        for r in assumptions.values()
        if r.get("flow_type") == "income" and r.get("enabled", True)
    )

    return {
        "mode": mode,
        "history_months": history_months,
        "horizon_years": horizon_years,
        "points": actual_points + future_points,
        "starting_liquid": start_liquid,
        "starting_retirement": start_retirement,
        "baseline_monthly_spend": spend_baseline,
        "baseline_monthly_income": income_baseline,
        "coverage_start": flows.get("coverage_start"),
        "split_start": flows.get("split_start"),
        "credit_card_history_start": flows.get("credit_card_history_start"),
        "method": flows.get("method"),
        "as_of": flows["as_of"],
    }


def upsert_assumption(user_id: int, payload: dict) -> CategoryAssumption:
    key = payload["category_key"]
    row = CategoryAssumption.query.filter_by(user_id=user_id, category_key=key).first()
    if not row:
        row = CategoryAssumption(
            user_id=user_id,
            category_key=key,
            label=payload.get("label") or key,
            flow_type=payload.get("flow_type") or "spend",
        )
        db.session.add(row)
    if "label" in payload and payload["label"]:
        row.label = payload["label"]
    if "flow_type" in payload and payload["flow_type"]:
        row.flow_type = payload["flow_type"]
    if "trailing_avg_override" in payload:
        val = payload["trailing_avg_override"]
        row.trailing_avg_override = Decimal(str(val)) if val is not None else None
    if "trend_annual_override" in payload:
        val = payload["trend_annual_override"]
        row.trend_annual_override = Decimal(str(val)) if val is not None else None
    if "seasonality_override" in payload:
        row.seasonality_override = payload["seasonality_override"]
    if "enabled" in payload:
        row.enabled = bool(payload["enabled"])
    db.session.commit()
    return row


def create_insertion(user_id: int, payload: dict) -> PlanInsertion:
    row = PlanInsertion(
        user_id=user_id,
        name=payload["name"],
        category_key=payload.get("category_key") or f"custom:{payload['name']}".lower().replace(" ", "_"),
        label=payload.get("label") or payload["name"],
        flow_type=payload.get("flow_type") or "spend",
        amount=Decimal(str(payload["amount"])),
        amount_mode=payload.get("amount_mode") or "monthly_delta",
        start_date=date.fromisoformat(payload["start_date"]),
        end_date=date.fromisoformat(payload["end_date"]) if payload.get("end_date") else None,
        notes=payload.get("notes"),
    )
    db.session.add(row)
    db.session.commit()
    return row


def delete_insertion(user_id: int, insertion_id: int) -> bool:
    row = db.session.get(PlanInsertion, insertion_id)
    if not row or row.user_id != user_id:
        return False
    db.session.delete(row)
    db.session.commit()
    return True
