from datetime import date

from sqlalchemy import func

from extensions import db
from models import Budget, Transaction, FinancialGoal

# Alert thresholds: percent of the budget used. Change them here to tune the alerts.
NOTICE_AT = 70
WARNING_AT = 90
EXCEEDED_AT = 100


def previous_month(month, year):
    return (12, year - 1) if month == 1 else (month - 1, year)


def next_month(month, year):
    return (1, year + 1) if month == 12 else (month + 1, year)


def level_for(percent):
    if percent >= EXCEEDED_AT:
        return "exceeded"
    if percent >= WARNING_AT:
        return "warning"
    if percent >= NOTICE_AT:
        return "notice"
    return "ok"


def alert_message(category, percent, level):
    if level == "exceeded":
        return f"You have exceeded your {category} budget."
    return f"You have used {int(percent)}% of your {category} budget."


def spent_by_category(user_id, month, year):
    """How much this user spent in each category during the given month."""
    start = date(year, month, 1)
    nm, ny = next_month(month, year)
    end = date(ny, nm, 1)
    rows = (
        db.session.query(Transaction.category_id, func.sum(Transaction.amount))
        .filter(
            Transaction.user_id == user_id,
            Transaction.type == "expense",
            Transaction.date >= start,
            Transaction.date < end,
        )
        .group_by(Transaction.category_id)
        .all()
    )
    return {category_id: float(total or 0) for category_id, total in rows}


def budget_progress(user_id, month, year):
    budgets = Budget.query.filter_by(user_id=user_id, month=month, year=year).all()
    spent = spent_by_category(user_id, month, year)

    items, alerts = [], []
    for b in budgets:
        amount = float(b.amount)
        used = spent.get(b.category_id, 0.0)
        percent = round(used / amount * 100, 1)
        level = level_for(percent)
        message = alert_message(b.category.name, percent, level) if level != "ok" else None
        items.append({
            "id": b.id,
            "category_id": b.category_id,
            "category": b.category.name,
            "amount": round(amount, 2),
            "spent": round(used, 2),
            "remaining": round(amount - used, 2),   # negative when over budget
            "percent": percent,
            "level": level,
            "message": message,
        })
        if message:
            alerts.append({"category": b.category.name, "level": level, "message": message, "percent": percent})

    items.sort(key=lambda i: i["percent"], reverse=True)
    alerts.sort(key=lambda a: a["percent"], reverse=True)

    total_budget = round(sum(i["amount"] for i in items), 2)
    total_spent = round(sum(i["spent"] for i in items), 2)
    return {
        "month": month,
        "year": year,
        "items": items,
        "alerts": alerts,
        "total_budget": total_budget,
        "total_spent": total_spent,
        "total_percent": round(total_spent / total_budget * 100, 1) if total_budget else 0,
    }


# ---------- goals ----------
def goal_dict(g, today=None):
    today = today or date.today()
    target = float(g.target_amount)
    current = float(g.current_amount)
    percent = round(current / target * 100, 1) if target > 0 else 0

    if current >= target:
        status = "Achieved"
    elif g.deadline and g.deadline < today:
        status = "Overdue"
    else:
        status = "In progress"

    return {
        "id": g.id,
        "name": g.name,
        "target": round(target, 2),
        "current": round(current, 2),
        "remaining": round(max(target - current, 0), 2),
        "percent": percent,
        "deadline": g.deadline.isoformat() if g.deadline else None,
        "days_left": (g.deadline - today).days if g.deadline else None,
        "status": status,
    }


def goals_for(user_id, today=None):
    rows = (
        FinancialGoal.query.filter_by(user_id=user_id)
        .order_by(FinancialGoal.created_at.desc(), FinancialGoal.id.desc())
        .all()
    )
    return [goal_dict(g, today) for g in rows]