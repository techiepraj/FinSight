from datetime import date, timedelta

import numpy as np
import pandas as pd

from extensions import db
from models import Transaction, Category
from services.budget_service import budget_progress, goals_for
from services.subscription_service import upcoming

PERIODS = {
    "this_month": "This month",
    "last_month": "Last month",
    "last_30": "Last 30 days",
    "last_6_months": "Last 6 months",
    "this_year": "This year",
    "all": "All time",
}
PERIOD_PHRASE = {
    "last_30": "the last 30 days",
    "last_6_months": "the last 6 months",
    "this_year": "this year so far",
    "all": "all time",
}
HIGHLIGHT = {"this_month": 5, "last_month": 4}   # which of the 6 monthly bars to emphasise


# ---------- small helpers ----------
def inr(value):
    """Format a number as rupees with Indian digit grouping, e.g. ₹1,23,456."""
    whole, frac = f"{abs(value):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    sign = "-" if value < 0 else ""
    return f"{sign}₹{whole}" + ("" if frac == "00" else f".{frac}")


def month_floor(d):
    return d.replace(day=1)


def add_months(d, n):
    """d must be the first day of a month."""
    index = d.year * 12 + (d.month - 1) + n
    return date(index // 12, index % 12 + 1, 1)


def resolve_period(period, today):
    """Return (start, end) dates for a period name. None means no limit."""
    if period == "last_month":
        end = month_floor(today) - timedelta(days=1)
        return month_floor(end), end
    if period == "last_30":
        return today - timedelta(days=29), today
    if period == "last_6_months":
        return add_months(month_floor(today), -5), today
    if period == "this_year":
        return date(today.year, 1, 1), today
    if period == "all":
        return None, None
    return month_floor(today), today  # "this_month" (default)


def slice_df(df, start, end):
    out = df
    if start:
        out = out[out["date"] >= pd.Timestamp(start)]
    if end:
        out = out[out["date"] <= pd.Timestamp(end)]
    return out


def windows(today):
    """This month so far, and the same days of last month."""
    cur_start = month_floor(today)
    prev_start = add_months(cur_start, -1)
    prev_last_day = (cur_start - timedelta(days=1)).day
    prev_end = prev_start.replace(day=min(today.day, prev_last_day))
    return cur_start, prev_start, prev_end


# ---------- loading data ----------
def load_frame(user_id):
    """All transactions of ONE user as a DataFrame."""
    rows = (
        db.session.query(
            Transaction.id, Transaction.date, Transaction.type, Transaction.amount,
            Transaction.category_id, Category.name, Transaction.title,
        )
        .join(Category, Transaction.category_id == Category.id)
        .filter(Transaction.user_id == user_id)
        .all()
    )
    df = pd.DataFrame(
        rows, columns=["id", "date", "type", "amount", "category_id", "category", "title"]
    )
    df["date"] = pd.to_datetime(df["date"])
    df["amount"] = df["amount"].astype(float)
    return df


# ---------- calculations ----------
def totals(df):
    income = float(df.loc[df["type"] == "income", "amount"].sum())
    expense = float(df.loc[df["type"] == "expense", "amount"].sum())
    savings = income - expense
    rate = round(savings / income * 100, 1) if income > 0 else None  # only when income > 0
    return {
        "income": round(income, 2),
        "expense": round(expense, 2),
        "savings": round(savings, 2),
        "savings_rate": rate,
        "count": int(len(df)),
    }


def category_breakdown(df):
    exp = df[df["type"] == "expense"]
    if exp.empty:
        return []
    spend = (
        exp.groupby(["category_id", "category"])["amount"].sum().sort_values(ascending=False)
    )
    total = float(spend.sum())
    if total <= 0:
        return []
    values = spend.to_numpy()
    percents = np.round(values / total * 100, 1)
    return [
        {"category_id": int(cid), "category": name, "amount": round(float(v), 2), "percent": float(p)}
        for (cid, name), v, p in zip(spend.index, values, percents)
    ]


def monthly_series(df, today, months=6):
    """Income, expense and savings for each of the last `months` months (zeros if empty)."""
    start = add_months(month_floor(today), -(months - 1))
    index = pd.period_range(start=pd.Timestamp(start), end=pd.Timestamp(today), freq="M")
    out = pd.DataFrame(0.0, index=index, columns=["income", "expense"])

    recent = df[df["date"] >= pd.Timestamp(start)]
    if not recent.empty:
        grouped = (
            recent.assign(month=recent["date"].dt.to_period("M"))
            .groupby(["month", "type"])["amount"]
            .sum()
            .unstack(fill_value=0.0)
        )
        for col in ("income", "expense"):
            if col in grouped.columns:
                out[col] = grouped[col].reindex(index, fill_value=0.0)

    out["savings"] = out["income"] - out["expense"]
    return {
        "labels": [p.strftime("%b %Y") for p in index],
        "income": np.round(out["income"].to_numpy(), 2).tolist(),
        "expense": np.round(out["expense"].to_numpy(), 2).tolist(),
        "savings": np.round(out["savings"].to_numpy(), 2).tolist(),
    }


def flow_data(scope):
    """Where the income went: spending by category plus what was kept."""
    t = totals(scope)
    income, expense = t["income"], t["expense"]
    base = max(income, expense)
    cats = category_breakdown(scope)

    items = []
    if base > 0:
        for c in cats[:6]:
            items.append({**c, "percent": round(c["amount"] / base * 100, 1)})
        rest = cats[6:]
        if rest:
            amount = round(sum(c["amount"] for c in rest), 2)
            items.append({"category_id": None, "category": "Smaller categories",
                          "amount": amount, "percent": round(amount / base * 100, 1)})
    saved = max(income - expense, 0)
    return {
        "base": round(base, 2),
        "income": income,
        "expense": expense,
        "saved": round(saved, 2),
        "saved_percent": round(saved / base * 100, 1) if base else 0,
        "overspent": round(max(expense - income, 0), 2),
        "items": items,
    }


def build_verdict(period, summary):
    n, s = summary["count"], summary["savings"]
    if n == 0:
        return {"before": "Nothing here yet.", "amount": None,
                "after": "Add a transaction to see your story."}
    ahead = s >= 0
    amount = round(abs(s))
    if period == "this_month":
        return {"before": "You are", "amount": amount, "after": ("ahead" if ahead else "behind") + " this month."}
    if period == "last_month":
        return {"before": "You finished last month", "amount": amount, "after": "ahead." if ahead else "behind."}
    phrase = PERIOD_PHRASE.get(period, "this period")
    return {"before": f"Across {phrase} you {'kept' if ahead else 'overspent by'}", "amount": amount, "after": "."}


def previous_rate(df, period, today):
    """Savings rate of the comparable earlier month, when there is one."""
    first = month_floor(today)
    if period == "this_month":
        start, end, label = add_months(first, -1), first - timedelta(days=1), "last month"
    elif period == "last_month":
        start, end, label = add_months(first, -2), add_months(first, -1) - timedelta(days=1), "the month before"
    else:
        return None, None
    return totals(slice_df(df, start, end))["savings_rate"], label


# ---------- things that deserve a look ----------
def unusual_transactions(df, today):
    """Expenses this month that are far above the usual amount in their category."""
    exp = df[df["type"] == "expense"]
    cur = exp[(exp["date"] >= pd.Timestamp(month_floor(today))) & (exp["date"] <= pd.Timestamp(today))]
    found = []
    for row in cur.sort_values("amount", ascending=False).itertuples():
        history = exp[(exp["category_id"] == row.category_id) & (exp["id"] != row.id)]
        if len(history) < 5:
            continue                      # not enough history to call anything unusual
        typical = float(history["amount"].median())
        if typical > 0 and row.amount >= 3 * typical and row.amount - typical >= 500:
            found.append({"id": int(row.id), "title": row.title, "category": row.category,
                          "amount": float(row.amount), "typical": typical})
        if len(found) == 2:
            break
    return found


def attention_items(df, today):
    if df.empty:
        return []
    cur_start, prev_start, prev_end = windows(today)
    cur = slice_df(df, cur_start, today)
    prev = slice_df(df, prev_start, prev_end)
    ym = cur_start.strftime("%Y-%m")
    items = []

    t = totals(cur)
    if t["income"] > 0 and t["expense"] > t["income"]:
        items.append({"key": f"overspend:{ym}", "kind": "red",
                      "title": "Spending is above income this month",
                      "text": f"You have spent {inr(t['expense'])} against {inr(t['income'])} of income.",
                      "action": "Got it"})

    cc = cur[cur["type"] == "expense"].groupby("category")["amount"].sum()
    pc = prev[prev["type"] == "expense"].groupby("category")["amount"].sum()
    jumps = []
    for cat, value in cc.items():
        before = float(pc.get(cat, 0))
        if value >= 500 and before > 0 and (value - before) / before >= 0.3:
            jumps.append((value - before, cat, float(value), before))
    jumps.sort(reverse=True)
    for _, cat, value, before in jumps[:2]:
        pct = round((value - before) / before * 100)
        items.append({"key": f"jump:{ym}:{cat}", "kind": "warn",
                      "title": f"{cat} is up {pct}% on last month",
                      "text": f"{inr(value)} so far, compared with {inr(before)} over the same days last month.",
                      "action": "Got it"})

    for u in unusual_transactions(df, today):
        items.append({"key": f"unusual:{u['id']}", "kind": "flag",
                      "title": f"{u['title']} ({inr(u['amount'])}) looks unusual for {u['category']}",
                      "text": f"Your typical {u['category']} transaction is about {inr(u['typical'])}. "
                              "Unusual does not mean something is wrong.",
                      "action": "It was expected"})
    return items[:4]


def build_insights(df, today):
    """Plain-language observations. Every sentence comes from the user's own numbers."""
    tips = []
    if df.empty:
        return tips
    cur_start, prev_start, prev_end = windows(today)
    cur = slice_df(df, cur_start, today)
    prev = slice_df(df, prev_start, prev_end)

    cur_exp = float(cur.loc[cur["type"] == "expense", "amount"].sum())
    prev_exp = float(prev.loc[prev["type"] == "expense", "amount"].sum())
    if cur_exp > 0 and prev_exp > 0:
        change = (cur_exp - prev_exp) / prev_exp * 100
        tips.append(f"Your spending so far this month is {abs(change):.0f}% "
                    f"{'higher' if change >= 0 else 'lower'} than the same days last month.")

    cats = category_breakdown(cur)
    if cats:
        top = cats[0]
        tips.append(f"{top['category']} is your biggest expense this month "
                    f"({top['percent']:.0f}% of spending, {inr(top['amount'])}).")

    t = totals(cur)
    if t["income"] > 0:
        tips.append(f"You have saved {t['savings_rate']:.0f}% of this month's income so far."
                    if t["savings"] >= 0 else "You have spent more than this month's income so far.")
    return tips[:4]


def recent_transactions(user_id, limit=5):
    rows = (
        db.session.query(Transaction, Category.name)
        .join(Category, Transaction.category_id == Category.id)
        .filter(Transaction.user_id == user_id)
        .order_by(Transaction.date.desc(), Transaction.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {"title": t.title, "category": name, "type": t.type,
         "amount": round(float(t.amount), 2), "date": t.date.isoformat()}
        for t, name in rows
    ]


# ---------- the one function the route calls ----------
def dashboard_data(user_id, period="this_month", today=None):
    today = today or date.today()
    if period not in PERIODS:
        period = "this_month"

    df = load_frame(user_id)
    start, end = resolve_period(period, today)
    scoped = slice_df(df, start, end)
    summary = totals(scoped)
    prev_rate, prev_label = previous_rate(df, period, today)

    budgets = budget_progress(user_id, today.month, today.year)
    ym = today.strftime("%Y-%m")
    budget_items = [
        {"key": f"budget:{ym}:{a['category']}",
         "kind": "red" if a["level"] == "exceeded" else "warn",
         "title": a["message"],
         "text": "Open Budgets to review the spending or raise the limit.",
         "action": "Got it"}
        for a in budgets["alerts"] if a["level"] in ("warning", "exceeded")
    ]

    coming = upcoming(user_id, today)
    sub_items = [
        {"key": f"sub:{s['id']}:{s['next_payment_date']}", "kind": "due",
         "title": f"{s['name']} " + ("is overdue" if s["days_until"] < 0
                                     else "is due today" if s["days_until"] == 0
                                     else f"renews in {s['days_until']} day{'s' if s['days_until'] > 1 else ''}"),
         "text": f"{inr(s['amount'])} on {s['next_payment_date']}.", "action": "Got it"}
        for s in coming if s["days_until"] <= 2
    ]
    attention = (budget_items + attention_items(df, today) + sub_items)[:5]

    return {
        "period": period,
        "period_label": PERIODS[period],
        "range": {"start": start.isoformat(), "end": end.isoformat()} if start else None,
        "has_data": bool(len(df)),
        "summary": summary,
        "balance": totals(df)["savings"],
        "rate": summary["savings_rate"],
        "prev_rate": prev_rate,
        "prev_label": prev_label,
        "verdict": build_verdict(period, summary),
        "flow": flow_data(scoped),
        "categories": category_breakdown(scoped),
        "monthly": monthly_series(df, today),
        "highlight": HIGHLIGHT.get(period),
        "attention": attention,
        "budgets": budgets,
        "goals": goals_for(user_id, today),
        "upcoming": coming,
        "insights": build_insights(df, today),
        "recent": recent_transactions(user_id),
    }
def analytics_overview(user_id, today=None):
    """Numbers for the Analytics page."""
    today = today or date.today()
    df = load_frame(user_id)
    if df.empty:
        return {"has_data": False}

    def pct(new, old):
        return round((new - old) / old * 100, 1) if old and old > 0 else None

    cur_start, prev_start, prev_end = windows(today)
    cur = slice_df(df, cur_start, today)
    prev = slice_df(df, prev_start, prev_end)
    ct, pt = totals(cur), totals(prev)

    # average monthly expense over complete months only
    exp = df[df["type"] == "expense"]
    avg_month = None
    first, last = month_floor(df["date"].min().date()), add_months(month_floor(today), -1)
    if first <= last:
        idx = pd.period_range(start=pd.Timestamp(first), end=pd.Timestamp(last), freq="M")
        series = exp.assign(m=exp["date"].dt.to_period("M")).groupby("m")["amount"].sum().reindex(idx, fill_value=0.0)
        avg_month = round(float(series.mean()), 2)

    largest = None
    if not exp.empty:
        row = exp.sort_values("amount", ascending=False).iloc[0]
        largest = {"title": row["title"], "amount": float(row["amount"]),
                   "category": row["category"], "date": row["date"].date().isoformat()}

    cats = category_breakdown(cur)
    prev_by_cat = prev[prev["type"] == "expense"].groupby("category")["amount"].sum()
    rows = [{"category": c["category"], "amount": c["amount"], "percent": c["percent"],
             "previous": round(float(prev_by_cat.get(c["category"], 0)), 2),
             "change": pct(c["amount"], float(prev_by_cat.get(c["category"], 0)))} for c in cats]

    yoy = None
    try:
        last_year_end = today.replace(year=today.year - 1)
    except ValueError:                       # 29 February
        last_year_end = today.replace(year=today.year - 1, day=28)
    ytd, ytd_prev = slice_df(df, date(today.year, 1, 1), today), slice_df(df, date(today.year - 1, 1, 1), last_year_end)
    if len(ytd_prev):
        a, b = totals(ytd), totals(ytd_prev)
        yoy = {"expense_change": pct(a["expense"], b["expense"]), "income_change": pct(a["income"], b["income"])}

    return {
        "has_data": True,
        "avg_monthly_expense": avg_month,
        "avg_daily_spending": round(ct["expense"] / today.day, 2),
        "income_change": pct(ct["income"], pt["income"]),
        "expense_change": pct(ct["expense"], pt["expense"]),
        "month_label": cur_start.strftime("%B %Y"),
        "transactions": int(len(df)),
        "largest_expense": largest,
        "highest_category": rows[0] if rows else None,
        "lowest_category": rows[-1] if rows else None,
        "categories": rows,
        "yoy": yoy,
    }
# =====================================================================
# Phase 9: trends, savings analysis, unusual spending
# =====================================================================
FREQ = {"day": "D", "week": "W-SUN", "month": "M", "year": "Y"}


def find_unusual(df, start, end, limit=5):
    """Expenses in [start, end] far above the usual amount for their category."""
    exp = df[df["type"] == "expense"]
    scope = slice_df(exp, start, end)
    found = []
    for row in scope.sort_values("amount", ascending=False).itertuples():
        history = exp[(exp["category_id"] == row.category_id) & (exp["id"] != row.id)]
        if len(history) < 5:
            continue                       # not enough history to call anything unusual
        typical = float(history["amount"].median())
        if typical > 0 and row.amount >= 3 * typical and row.amount - typical >= 500:
            found.append({"id": int(row.id), "title": row.title, "category": row.category,
                          "amount": float(row.amount), "typical": round(typical, 2),
                          "date": row.date.date().isoformat()})
        if len(found) == limit:
            break
    return found


def savings_analysis(df, today):
    m = monthly_series(df, today, 6)
    rows = []
    for i, label in enumerate(m["labels"]):
        inc, exp, sav = m["income"][i], m["expense"][i], m["savings"][i]
        rows.append({"label": label, "income": inc, "expense": exp, "savings": sav,
                     "rate": round(sav / inc * 100, 1) if inc > 0 else None,
                     "partial": i == len(m["labels"]) - 1})
    done = [r for r in rows if not r["partial"] and (r["income"] or r["expense"])]
    avg = round(sum(r["savings"] for r in done) / len(done), 2) if done else None

    statements = []
    if len(done) >= 2:
        a, b = done[-1], done[-2]
        word = "increased" if a["savings"] > b["savings"] else "decreased" if a["savings"] < b["savings"] else None
        if word:
            statements.append(f"Your savings {word} compared with the previous month ({a['label']} against {b['label']}).")
        word = "increased" if a["expense"] > b["expense"] else "decreased" if a["expense"] < b["expense"] else None
        if word:
            statements.append(f"Your expenses {word} compared with the previous month.")
    return {"rows": rows, "avg_savings": avg, "statements": statements}


def analytics_extras(user_id, today=None):
    today = today or date.today()
    df = load_frame(user_id)
    if df.empty:
        return {"has_data": False}
    return {"has_data": True,
            "savings": savings_analysis(df, today),
            "unusual": find_unusual(df, today - timedelta(days=90), today),
            "insights": build_insights(df, today)}


def trend_data(user_id, range_key, by="day", frm=None, to=None, today=None):
    """Income and expense over time, bucketed by day, week, month or year."""
    today = today or date.today()
    if range_key == "last_7":
        start, end = today - timedelta(days=6), today
    elif range_key == "custom":
        try:
            start, end = date.fromisoformat(str(frm)), date.fromisoformat(str(to))
        except ValueError:
            raise ValueError("Choose a valid start and end date.")
        if start > end:
            raise ValueError("The start date must not be after the end date.")
    elif range_key in PERIODS:
        start, end = resolve_period(range_key, today)
    else:
        raise ValueError("Unknown range.")

    df = load_frame(user_id)
    end = end or today
    if start is None:
        start = df["date"].min().date() if not df.empty else today
    if (end - start).days > 3660:
        raise ValueError("Please choose a range shorter than ten years.")

    days = (end - start).days + 1
    by = by if by in FREQ else "day"
    if by == "day" and days > 120:
        by = "week"                       # too many points to read, so group them
    if by in ("day", "week") and days > 800:
        by = "month"

    freq = FREQ[by]
    idx = pd.period_range(start=pd.Timestamp(start), end=pd.Timestamp(end), freq=freq)
    out = pd.DataFrame(0.0, index=idx, columns=["income", "expense"])
    d = slice_df(df, start, end)
    if not d.empty:
        g = (d.assign(p=d["date"].dt.to_period(freq)).groupby(["p", "type"])["amount"]
             .sum().unstack(fill_value=0.0))
        for col in ("income", "expense"):
            if col in g.columns:
                out[col] = g[col].reindex(idx, fill_value=0.0)

    fmt = {"day": "%d %b", "week": "Week of %d %b", "month": "%b %Y", "year": "%Y"}[by]
    return {
        "by": by,
        "range": {"start": start.isoformat(), "end": end.isoformat()},
        "labels": [p.start_time.strftime(fmt) for p in idx],
        "income": np.round(out["income"].to_numpy(), 2).tolist(),
        "expense": np.round(out["expense"].to_numpy(), 2).tolist(),
        "total_expense": round(float(out["expense"].sum()), 2),
        "total_income": round(float(out["income"].sum()), 2),
        "average_expense": round(float(out["expense"].mean()), 2) if len(idx) else 0,
    }