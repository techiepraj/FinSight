from datetime import date
from decimal import Decimal

import pytest

from extensions import db
from models import Category, Transaction, User
from services.budget_service import level_for, alert_message


def add_expense(email, category, amount, when):
    user = User.query.filter_by(email=email).one()
    cat = Category.query.filter_by(name=category, type="expense", is_default=True).one()
    db.session.add(Transaction(
        user_id=user.id, category_id=cat.id, type="expense", title="x",
        amount=Decimal(str(amount)), payment_method="UPI", date=when,
    ))
    db.session.commit()


def new_budget(client, cat, category="Food", amount="10000", month=9, year=2026):
    return client.post("/api/budgets", json={
        "category_id": cat(category), "amount": amount, "month": month, "year": year})


def get_budgets(client, month=9, year=2026):
    return client.get(f"/api/budgets?month={month}&year={year}").get_json()


def test_levels_follow_the_thresholds():
    assert level_for(0) == "ok"
    assert level_for(69.9) == "ok"
    assert level_for(70) == "notice"
    assert level_for(89.9) == "notice"
    assert level_for(90) == "warning"
    assert level_for(99.9) == "warning"
    assert level_for(100) == "exceeded"
    assert level_for(150) == "exceeded"


def test_alert_messages_match_the_spec():
    assert alert_message("Food", 70.4, "notice") == "You have used 70% of your Food budget."
    assert alert_message("Food", 92.8, "warning") == "You have used 92% of your Food budget."
    assert alert_message("Food", 120, "exceeded") == "You have exceeded your Food budget."


def test_progress_matches_the_project_example(client_a, cat):
    assert new_budget(client_a, cat).status_code == 201
    add_expense("a@example.com", "Food", 8500, date(2026, 9, 10))
    add_expense("a@example.com", "Food", 999, date(2026, 8, 10))     # another month: ignored
    add_expense("a@example.com", "Rent", 5000, date(2026, 9, 10))    # another category: ignored

    data = get_budgets(client_a)
    item = data["items"][0]
    assert item["amount"] == 10000.0
    assert item["spent"] == 8500.0
    assert item["remaining"] == 1500.0
    assert item["percent"] == 85.0
    assert item["level"] == "notice"
    assert [a["message"] for a in data["alerts"]] == ["You have used 85% of your Food budget."]


def test_exceeded_budget(client_a, cat):
    new_budget(client_a, cat, amount="1000")
    add_expense("a@example.com", "Food", 1200, date(2026, 9, 10))
    item = get_budgets(client_a)["items"][0]
    assert item["level"] == "exceeded"
    assert item["remaining"] == -200.0
    assert item["message"] == "You have exceeded your Food budget."


def test_income_category_is_rejected(client_a, cat):
    r = client_a.post("/api/budgets", json={
        "category_id": cat("Salary", "income"), "amount": "100", "month": 9, "year": 2026})
    assert r.status_code == 400
    assert "category_id" in r.get_json()["errors"]


def test_duplicate_budget_is_rejected(client_a, cat):
    assert new_budget(client_a, cat).status_code == 201
    r = new_budget(client_a, cat)
    assert r.status_code == 400
    assert "already exists" in r.get_json()["errors"]["category_id"]


@pytest.mark.parametrize("amount", ["0", "-10", "abc", "10.555", ""])
def test_invalid_amount(client_a, cat, amount):
    r = new_budget(client_a, cat, amount=amount)
    assert r.status_code == 400
    assert "amount" in r.get_json()["errors"]


def test_invalid_month(client_a, cat):
    assert new_budget(client_a, cat, month=13).status_code == 400


def test_users_are_isolated(client_a, client_b, cat):
    bid = new_budget(client_a, cat).get_json()["id"]
    add_expense("b@example.com", "Food", 9999, date(2026, 9, 10))   # Bob's spending

    assert get_budgets(client_b)["items"] == []
    assert get_budgets(client_a)["items"][0]["spent"] == 0.0        # not affected by Bob
    assert client_b.put(f"/api/budgets/{bid}", json={"amount": "1"}).status_code == 404
    assert client_b.delete(f"/api/budgets/{bid}").status_code == 404
    assert len(get_budgets(client_a)["items"]) == 1


def test_update_and_delete(client_a, cat):
    bid = new_budget(client_a, cat).get_json()["id"]
    assert client_a.put(f"/api/budgets/{bid}", json={"amount": "2500"}).status_code == 200
    assert get_budgets(client_a)["items"][0]["amount"] == 2500.0
    assert client_a.delete(f"/api/budgets/{bid}").status_code == 200
    assert get_budgets(client_a)["items"] == []


def test_copy_previous_month(client_a, cat):
    new_budget(client_a, cat, "Food", "5000", month=8)
    new_budget(client_a, cat, "Rent", "12000", month=8)
    r = client_a.post("/api/budgets/copy-previous", json={"month": 9, "year": 2026})
    assert r.get_json()["created"] == 2
    assert len(get_budgets(client_a)["items"]) == 2
    assert client_a.post("/api/budgets/copy-previous", json={"month": 9, "year": 2026}).get_json()["created"] == 0


def test_budget_api_requires_login(client):
    assert client.get("/api/budgets").status_code == 401