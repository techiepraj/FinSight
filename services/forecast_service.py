from datetime import date

import numpy as np
import pandas as pd

from services.analytics_service import load_frame, month_floor, add_months

MIN_MONTHS = 3          # fewest full months of history we need before we will forecast
NOT_ENOUGH = "Not enough historical data to generate a reliable forecast."
DISCLAIMER = ("This is an estimate based on your past spending, not a guarantee. "
              "It becomes more useful as you record more months.")


def full_month_expenses(df, today):
    """Total expenses for each complete month before the current one (zeros included)."""
    exp = df[df["type"] == "expense"]
    if df.empty:
        return []
    first = month_floor(df["date"].min().date())
    last = add_months(month_floor(today), -1)
    if first > last:
        return []
    index = pd.period_range(start=pd.Timestamp(first), end=pd.Timestamp(last), freq="M")
    by_month = exp.assign(m=exp["date"].dt.to_period("M")).groupby("m")["amount"].sum()
    series = by_month.reindex(index, fill_value=0.0)
    return [(p.strftime("%b %Y"), float(v)) for p, v in series.items()][-12:]


def forecast(user_id, today=None, df=None):
    today = today or date.today()
    df = load_frame(user_id) if df is None else df
    history = full_month_expenses(df, today)
    next_label = add_months(month_floor(today), 1).strftime("%b %Y")

    base = {"next_label": next_label, "months_available": len(history), "months_needed": MIN_MONTHS,
            "history": [{"label": l, "expense": round(v, 2)} for l, v in history]}
    if len(history) < MIN_MONTHS:
        return {**base, "ready": False, "message": NOT_ENOUGH}

    values = np.array([v for _, v in history])
    moving_avg = float(values[-3:].mean())

    trend = None
    if len(values) >= 4:                                   # a trend line needs at least 4 points
        slope, intercept = np.polyfit(np.arange(len(values)), values, 1)
        trend = max(float(slope * len(values) + intercept), 0.0)

    estimate = moving_avg if trend is None else (moving_avg + trend) / 2
    spread = float(values[-6:].std())
    models = "the average of your last 3 months" + (" and a straight-line trend through all months" if trend is not None else "")

    return {
        **base,
        "ready": True,
        "estimate": round(estimate, 2),
        "low": round(max(estimate - spread, 0), 2),
        "high": round(estimate + spread, 2),
        "moving_average": round(moving_avg, 2),
        "linear_trend": round(trend, 2) if trend is not None else None,
        "explain": (f"Based on your expenses from {history[0][0]} to {history[-1][0]} "
                    f"({len(history)} full months), using {models}."),
        "disclaimer": DISCLAIMER,
    }