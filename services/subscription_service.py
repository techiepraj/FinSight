import calendar
from datetime import date, timedelta

from models import Subscription

CYCLES = ("weekly", "monthly", "quarterly", "yearly")
STATUSES = ("active", "paused", "cancelled")
# how many months one billing cycle is worth, as a fraction of a month
FACTOR = {"weekly": 52 / 12, "monthly": 1, "quarterly": 1 / 3, "yearly": 1 / 12}


def monthly_cost(amount, cycle):
    return float(amount) * FACTOR[cycle]


def add_months(d, n):
    index = d.year * 12 + (d.month - 1) + n
    year, month = divmod(index, 12)
    month += 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def advance(d, cycle):
    """The next due date one billing cycle after d."""
    if cycle == "weekly":
        return d + timedelta(days=7)
    return add_months(d, {"monthly": 1, "quarterly": 3, "yearly": 12}[cycle])


def sub_dict(s, today=None):
    today = today or date.today()
    days = (s.next_payment_date - today).days
    monthly = monthly_cost(s.amount, s.billing_cycle)
    return {
        "id": s.id,
        "name": s.name,
        "amount": round(float(s.amount), 2),
        "billing_cycle": s.billing_cycle,
        "next_payment_date": s.next_payment_date.isoformat(),
        "days_until": days,
        "overdue": s.status == "active" and days < 0,
        "category_id": s.category_id,
        "category": s.category.name if s.category else None,
        "notes": s.notes or "",
        "status": s.status,
        "monthly": round(monthly, 2),
        "yearly": round(monthly * 12, 2),
    }


def subscriptions_summary(user_id, today=None):
    today = today or date.today()
    rows = Subscription.query.filter_by(user_id=user_id).all()
    items = [sub_dict(s, today) for s in rows]
    order = {"active": 0, "paused": 1, "cancelled": 2}
    items.sort(key=lambda i: (order[i["status"]], i["next_payment_date"], i["name"].lower()))

    active = [i for i in items if i["status"] == "active"]
    monthly_total = round(sum(i["monthly"] for i in active), 2)
    return {
        "items": items,
        "active_count": len(active),
        "monthly_total": monthly_total,
        "yearly_total": round(monthly_total * 12, 2),
    }


def upcoming(user_id, today=None, days=14):
    """Active subscriptions that are overdue or due within the next `days` days."""
    today = today or date.today()
    rows = Subscription.query.filter_by(user_id=user_id, status="active").all()
    items = [sub_dict(s, today) for s in rows]
    items = [i for i in items if i["days_until"] <= days]
    items.sort(key=lambda i: i["days_until"])
    return items