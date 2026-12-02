from datetime import date
from decimal import Decimal

from extensions import db
from models import Category, Transaction
from services.analytics_service import dashboard_data, inr, resolve_period

TODAY = date(2026, 9, 25)


def add(user, kind, category, amount, when, title="item"):
    cat = Category.query.filter_by(name=category, type=kind, is_default=True).one()
    db.session.add(Transaction(
        user_id=user.id, category_id=cat.id, type=kind, title=title,
        amount=Decimal(str(amount)), payment_method="UPI", date=when,
    ))
    db.session.commit()


def data(user, period="this_month"):
    return dashboard_data(user.id, period, today=TODAY)


# ---------- helpers ----------
def test_inr_formatting():
    assert inr(0) == "₹0"
    assert inr(450.5) == "₹450.50"
    assert inr(1234) == "₹1,234"
    assert inr(123456) == "₹1,23,456"
    assert inr(-500) == "-₹500"


def test_resolve_period():
    assert resolve_period("this_month", TODAY) == (date(2026, 9, 1), TODAY)
    assert resolve_period("last_month", TODAY) == (date(2026, 8, 1), date(2026, 8, 31))
    assert resolve_period("last_30", TODAY) == (date(2026, 8, 27), TODAY)
    assert resolve_period("last_6_months", TODAY) == (date(2026, 4, 1), TODAY)
    assert resolve_period("this_year", TODAY) == (date(2026, 1, 1), TODAY)
    assert resolve_period("all", TODAY) == (None, None)


# ---------- the headline numbers ----------
def test_summary_matches_the_project_example(app, make_user):
    user = make_user("u@example.com")
    add(user, "income", "Salary", 50000, date(2026, 9, 1))
    add(user, "expense", "Food", 20000, date(2026, 9, 2))
    add(user, "expense", "Rent", 12500, date(2026, 9, 5))

    d = data(user)
    assert d["summary"]["income"] == 50000.0
    assert d["summary"]["expense"] == 32500.0
    assert d["summary"]["savings"] == 17500.0
    assert d["summary"]["savings_rate"] == 35.0
    assert d["balance"] == 17500.0
    assert d["verdict"] == {"before": "You are", "amount": 17500, "after": "ahead this month."}


def test_savings_rate_is_none_without_income(app, make_user):
    user = make_user("u@example.com")
    add(user, "expense", "Food", 500, date(2026, 9, 2))
    d = data(user)
    assert d["summary"]["savings_rate"] is None
    assert d["rate"] is None


def test_verdict_when_spending_exceeds_income(app, make_user):
    user = make_user("u@example.com")
    add(user, "income", "Salary", 1000, date(2026, 9, 1))
    add(user, "expense", "Food", 1500, date(2026, 9, 5))
    d = data(user)
    assert d["verdict"] == {"before": "You are", "amount": 500, "after": "behind this month."}


def test_verdict_for_last_month(app, make_user):
    user = make_user("u@example.com")
    add(user, "income", "Salary", 3000, date(2026, 8, 1))
    add(user, "expense", "Food", 1000, date(2026, 8, 5))
    d = data(user, "last_month")
    assert d["verdict"]["before"] == "You finished last month"
    assert d["verdict"]["amount"] == 2000


def test_empty_user_does_not_break(app, make_user):
    user = make_user("u@example.com")
    d = data(user)
    assert d["has_data"] is False
    assert d["summary"]["income"] == 0
    assert d["verdict"]["amount"] is None
    assert d["verdict"]["before"] == "Nothing here yet."
    assert d["categories"] == []
    assert d["flow"]["items"] == []
    assert d["attention"] == []
    assert d["insights"] == []
    assert len(d["monthly"]["labels"]) == 6


def test_other_users_data_is_never_included(app, make_user):
    a = make_user("a@example.com")
    b = make_user("b@example.com")
    add(a, "income", "Salary", 1000, date(2026, 9, 1))
    add(b, "income", "Salary", 99999, date(2026, 9, 1))
    assert data(a, "all")["summary"]["income"] == 1000.0


def test_period_selection(app, make_user):
    user = make_user("u@example.com")
    add(user, "expense", "Food", 100, date(2026, 8, 15))
    add(user, "expense", "Food", 40, date(2026, 9, 10))
    assert data(user, "this_month")["summary"]["expense"] == 40.0
    assert data(user, "last_month")["summary"]["expense"] == 100.0
    assert data(user, "all")["summary"]["expense"] == 140.0


def test_previous_rate_compares_with_last_month(app, make_user):
    user = make_user("u@example.com")
    add(user, "income", "Salary", 1000, date(2026, 8, 5))
    add(user, "expense", "Food", 500, date(2026, 8, 10))
    add(user, "income", "Salary", 2000, date(2026, 9, 2))
    add(user, "expense", "Food", 500, date(2026, 9, 5))
    d = data(user)
    assert d["rate"] == 75.0
    assert d["prev_rate"] == 50.0
    assert d["prev_label"] == "last month"


def test_monthly_series_covers_six_months(app, make_user):
    user = make_user("u@example.com")
    add(user, "income", "Salary", 1000, date(2026, 9, 1))
    monthly = data(user)["monthly"]
    assert monthly["labels"][0] == "Apr 2026"
    assert monthly["labels"][-1] == "Sep 2026"
    assert monthly["income"][-1] == 1000.0
    assert monthly["income"][0] == 0.0
    assert data(user)["highlight"] == 5


# ---------- the money flow ----------
def test_flow_shares_are_relative_to_income(app, make_user):
    user = make_user("u@example.com")
    add(user, "income", "Salary", 50000, date(2026, 9, 1))
    add(user, "expense", "Food", 20000, date(2026, 9, 2))
    add(user, "expense", "Rent", 12500, date(2026, 9, 5))
    flow = data(user)["flow"]
    assert flow["base"] == 50000.0
    assert [i["category"] for i in flow["items"]] == ["Food", "Rent"]
    assert [i["percent"] for i in flow["items"]] == [40.0, 25.0]
    assert flow["saved"] == 17500.0
    assert flow["saved_percent"] == 35.0
    assert flow["overspent"] == 0.0


def test_flow_when_overspent(app, make_user):
    user = make_user("u@example.com")
    add(user, "income", "Salary", 1000, date(2026, 9, 1))
    add(user, "expense", "Food", 1500, date(2026, 9, 5))
    flow = data(user)["flow"]
    assert flow["base"] == 1500.0
    assert flow["saved"] == 0.0
    assert flow["overspent"] == 500.0


def test_category_percentages(app, make_user):
    user = make_user("u@example.com")
    add(user, "expense", "Food", 750, date(2026, 9, 2))
    add(user, "expense", "Rent", 250, date(2026, 9, 3))
    cats = data(user)["categories"]
    assert [c["category"] for c in cats] == ["Food", "Rent"]
    assert [c["percent"] for c in cats] == [75.0, 25.0]


# ---------- needs attention ----------
def test_attention_overspending(app, make_user):
    user = make_user("u@example.com")
    add(user, "income", "Salary", 1000, date(2026, 9, 1))
    add(user, "expense", "Food", 1500, date(2026, 9, 5))
    keys = [a["key"] for a in data(user)["attention"]]
    assert "overspend:2026-09" in keys


def test_attention_category_jump(app, make_user):
    user = make_user("u@example.com")
    add(user, "expense", "Food", 1000, date(2026, 8, 10))
    add(user, "expense", "Food", 1500, date(2026, 9, 10))
    titles = [a["title"] for a in data(user)["attention"]]
    assert "Food is up 50% on last month" in titles


def test_unusual_transaction_is_flagged_but_never_called_fraud(app, make_user):
    user = make_user("u@example.com")
    for day in range(1, 7):
        add(user, "expense", "Food", 300, date(2026, 8, day))
    add(user, "expense", "Food", 3000, date(2026, 9, 10), title="Big dinner")
    items = [a for a in data(user)["attention"] if a["key"].startswith("unusual:")]
    assert len(items) == 1
    assert "looks unusual" in items[0]["title"]
    assert "fraud" not in (items[0]["title"] + items[0]["text"]).lower()


def test_no_unusual_flag_without_enough_history(app, make_user):
    user = make_user("u@example.com")
    add(user, "expense", "Food", 300, date(2026, 8, 1))
    add(user, "expense", "Food", 3000, date(2026, 9, 10))
    keys = [a["key"] for a in data(user)["attention"]]
    assert not any(k.startswith("unusual:") for k in keys)


def test_insights_compare_with_last_month(app, make_user):
    user = make_user("u@example.com")
    add(user, "expense", "Food", 100, date(2026, 8, 15))
    add(user, "expense", "Food", 40, date(2026, 9, 10))
    tips = data(user)["insights"]
    assert any("lower than the same days last month" in t for t in tips)


# ---------- the API and the pages ----------
def test_dashboard_api_and_page(client_a, client):
    r = client_a.get("/api/dashboard?period=all")
    assert r.status_code == 200
    assert {"verdict", "flow", "summary", "monthly", "attention", "insights", "recent"} <= set(r.get_json())
    assert client.get("/api/dashboard").status_code == 401
    assert client_a.get("/dashboard").status_code == 200


def test_dashboard_api_is_private(client_a, client_b, cat):
    client_a.post("/api/transactions", json={
        "type": "expense", "title": "Lunch", "amount": "200", "category_id": cat("Food"),
        "payment_method": "UPI", "date": date.today().isoformat()})
    assert client_a.get("/api/dashboard?period=all").get_json()["has_data"] is True
    assert client_b.get("/api/dashboard?period=all").get_json()["has_data"] is False