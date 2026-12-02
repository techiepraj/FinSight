from datetime import date
from decimal import Decimal

from extensions import db
from models import Category, Transaction
from services.forecast_service import forecast, NOT_ENOUGH

TODAY = date(2026, 9, 25)


def add_month(user, month, amount):
    cat = Category.query.filter_by(name="Food", type="expense", is_default=True).one()
    db.session.add(Transaction(user_id=user.id, category_id=cat.id, type="expense", title="x",
                               amount=Decimal(str(amount)), payment_method="UPI", date=date(2026, month, 10)))
    db.session.commit()


def test_no_forecast_without_history(app, make_user):
    user = make_user("u@example.com")
    f = forecast(user.id, today=TODAY)
    assert f["ready"] is False and f["message"] == NOT_ENOUGH


def test_two_months_is_still_not_enough(app, make_user):
    user = make_user("u@example.com")
    add_month(user, 7, 100)
    add_month(user, 8, 200)
    assert forecast(user.id, today=TODAY)["ready"] is False


def test_forecast_uses_average_and_trend(app, make_user):
    user = make_user("u@example.com")
    for month, amount in [(5, 100), (6, 200), (7, 300), (8, 400)]:
        add_month(user, month, amount)
    f = forecast(user.id, today=TODAY)
    assert f["ready"] is True
    assert f["moving_average"] == 300.0
    assert f["linear_trend"] == 500.0
    assert f["estimate"] == 400.0
    assert f["low"] < f["estimate"] < f["high"]
    assert f["next_label"] == "Oct 2026"
    assert "estimate" in f["disclaimer"].lower()
    assert len(f["history"]) == 4


def test_three_months_uses_the_average_only(app, make_user):
    user = make_user("u@example.com")
    for month, amount in [(6, 100), (7, 200), (8, 300)]:
        add_month(user, month, amount)
    f = forecast(user.id, today=TODAY)
    assert f["ready"] is True and f["linear_trend"] is None and f["estimate"] == 200.0


def test_current_partial_month_is_ignored(app, make_user):
    user = make_user("u@example.com")
    for month, amount in [(6, 100), (7, 100), (8, 100), (9, 99999)]:
        add_month(user, month, amount)
    assert forecast(user.id, today=TODAY)["moving_average"] == 100.0


def test_forecast_is_private(client_a, client_b, cat):
    client_a.post("/api/transactions", json={"type": "expense", "title": "x", "amount": "100",
        "category_id": cat("Food"), "payment_method": "UPI", "date": "2026-01-10"})
    data = client_b.get("/api/analytics").get_json()
    assert data["overview"]["has_data"] is False
    assert data["forecast"]["ready"] is False


def test_analytics_api_shape(client_a, client):
    r = client_a.get("/api/analytics")
    assert r.status_code == 200 and {"overview", "forecast"} <= set(r.get_json())
    assert client.get("/api/analytics").status_code == 401
    assert client_a.get("/analytics").status_code == 200